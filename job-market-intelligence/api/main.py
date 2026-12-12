from __future__ import annotations

import base64
import binascii
import io
import json
import logging
import secrets
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock, Thread
from typing import Any, Callable
from urllib.parse import quote
from uuid import uuid4

import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.config import Settings
from api.cv_parser import extract_candidate_profile, extract_cv_text
from api.repository import PERSONAL_FIELDS, JsonRepository, MongoRepository, create_repository
from api.schemas import (
    ApplicationCreate,
    AdminUserCreate,
    AdminUserUpdate,
    CVProfileExtractRequest,
    CandidateProfileUpdate,
    LoginRequest,
    OfferCreate,
    RegisterRequest,
    Role,
    SkillCreate,
    SkillUpdate,
    TokenResponse,
)
from api.security import create_access_token, decode_access_token, verify_password
from ml.matching import rank_candidates, score_match

LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

bearer_scheme = HTTPBearer(auto_error=False)
RepositoryType = JsonRepository | MongoRepository


def _run_offer_refresh(app: FastAPI) -> None:
    refresh_state = app.state.offer_refresh_state
    lock: Lock = app.state.offer_refresh_lock
    try:
        from scraping.runner import refresh_catalog

        result = refresh_catalog(
            app.state.settings.project_root / "data_lake",
            app.state.repository.list_offers(),
        )
        finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if result["updated_sources"] == 0:
            error = "Aucune source n'a pu être actualisée; le catalogue existant est conservé."
            with lock:
                refresh_state.update({
                    "status": "failed",
                    "finished_at": finished_at,
                    "total_offers": len(app.state.repository.list_offers()),
                    "sources": result["sources"],
                    "error": error,
                })
            return

        app.state.repository.replace_catalog_offers(result["offers"])
        from scraping.storage import LocalDataLake

        LocalDataLake(app.state.settings.project_root / "data_lake").write_json(
            "scraping_summary.json",
            {
                "source_count": len(result["sources"]),
                "offers_count": len(result["offers"]),
                "real_offers_count": sum(
                    offer.get("data_quality") == "real" for offer in result["offers"]
                ),
                "fallback_offers_count": 0,
                "sources": result["sources"],
                "catalog_offer_ids": result["catalog_offer_ids"],
                "generated_at": finished_at,
            },
        )
        state = "partial" if result["failed_sources"] else "complete"
        with lock:
            refresh_state.update({
                "status": state,
                "finished_at": finished_at,
                "total_offers": len(result["offers"]),
                "sources": result["sources"],
                "error": None,
            })
    except Exception as exc:
        LOGGER.exception("Actualisation du catalogue des offres échouée")
        with lock:
            refresh_state.update({
                "status": "failed",
                "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "error": str(exc),
            })


def _load_offer_refresh_state(settings: Settings, offer_count: int) -> dict[str, Any]:
    state: dict[str, Any] = {
        "status": "idle",
        "started_at": None,
        "finished_at": None,
        "total_offers": offer_count,
        "sources": {},
        "error": None,
    }
    summary_path = settings.project_root / "data_lake" / "scraping_summary.json"
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return state
    except json.JSONDecodeError:
        LOGGER.warning("Le rapport de collecte %s n'est pas un JSON valide.", summary_path)
        return state

    if not isinstance(summary, dict) or not summary.get("generated_at"):
        return state
    try:
        finished_at = datetime.fromisoformat(str(summary["generated_at"]))
    except ValueError:
        LOGGER.warning("Date de collecte invalide dans %s.", summary_path)
        return state
    if finished_at.tzinfo is None:
        finished_at = finished_at.replace(tzinfo=timezone.utc)

    sources: dict[str, dict[str, Any]] = {}
    for source, result in (summary.get("sources") or {}).items():
        if not isinstance(result, dict):
            continue
        real_count = int(result.get("real_offers", result.get("offers", 0)) or 0)
        source_status = result.get("status")
        if source_status not in {"updated", "stale", "unavailable"}:
            source_status = "updated" if real_count else "unavailable"
        sources[str(source)] = {
            "status": source_status,
            "offers": int(result.get("offers", real_count) or 0),
            "retained": int(result.get("retained", real_count if source_status == "stale" else 0) or 0),
            "error": result.get("error"),
        }

    failed = sum(result["status"] != "updated" for result in sources.values())
    state.update({
        "status": "partial" if failed else "complete",
        "finished_at": finished_at.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "total_offers": int(summary.get("offers_count", offer_count) or offer_count),
        "sources": sources,
    })
    return state


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in user.items() if key != "password_hash"}


def _candidate_public(candidate: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in candidate.items() if key not in PERSONAL_FIELDS}


def _normalize_email(value: str) -> str:
    return value.strip().casefold()


def _require_authenticated_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    settings: Settings = request.app.state.settings
    try:
        claims = decode_access_token(credentials.credentials, settings)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_id = claims.get("sub")
    user = request.app.state.repository.get_user(str(user_id)) if user_id else None
    if user is None or not user.get("active") or not user.get("consent"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or unavailable",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_roles(*allowed_roles: Role) -> Callable[..., dict[str, Any]]:
    allowed = {role.value for role in allowed_roles}

    def role_dependency(
        user: dict[str, Any] = Depends(_require_authenticated_user),
    ) -> dict[str, Any]:
        if user.get("role") not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role for this operation",
            )
        return user

    return role_dependency


def create_app(
    settings: Settings | None = None,
    repository: RepositoryType | None = None,
) -> FastAPI:
    configuration = settings or Settings.from_env(PROJECT_ROOT)
    if configuration.access_token_minutes < 1:
        raise ValueError("ACCESS_TOKEN_MINUTES must be positive")
    if configuration.seed_demo_users and not configuration.demo_accounts:
        raise ValueError("Demo-account seeding is enabled but no complete demo accounts are configured")
    if configuration.seed_demo_users and any(len(account.password) < 12 for account in configuration.demo_accounts):
        raise ValueError("Demo account passwords must contain at least 12 characters")

    repo = repository or create_repository(
        configuration,
        configuration.storage_backend,
        configuration.mongo_uri,
        configuration.mongo_database,
    )
    if configuration.seed_demo_users:
        repo.seed_demo_users()

    app = FastAPI(
        title="Job Market Intelligence API",
        description="API d'analyse et de matching du marché de l'emploi marocain.",
        version="0.5.0",
    )
    app.state.settings = configuration
    app.state.repository = repo
    app.state.offer_refresh_lock = Lock()
    app.state.offer_refresh_state = _load_offer_refresh_state(
        configuration,
        len(repo.list_offers()),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(configuration.allowed_origins),
        allow_origin_regex=(
            r"^http://(?:localhost|127\.0\.0\.1)(?::\d+)?$"
            if configuration.allow_localhost_dev_origins
            else None
        ),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/api/v1/auth/register",
        status_code=status.HTTP_201_CREATED,
        tags=["authentication"],
    )
    def register(payload: RegisterRequest, request: Request) -> dict[str, Any]:
        if payload.consent is not True:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit consent is required to create an account",
            )
        configuration: Settings = request.app.state.settings
        if payload.role == Role.admin:
            if not configuration.admin_invite_code:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Admin self-registration is not configured",
                )
            if not payload.admin_invite_code or not secrets.compare_digest(
                payload.admin_invite_code, configuration.admin_invite_code
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid administrator invitation code",
                )
        elif payload.admin_invite_code:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An invitation code is only accepted for administrator registration",
            )
        repo: RepositoryType = request.app.state.repository
        try:
            user = repo.create_user(
                email=_normalize_email(payload.email),
                password=payload.password,
                role=payload.role.value,
                consent=True,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        if user["role"] == Role.candidate.value:
            repo.save_candidate({
                "id": user["id"],
                "source": "consented_user",
                "status": "active",
                "city": "",
                "region": "",
                "role": "",
                "experience_years": 0,
                "education_level": "",
                "languages": [],
                "skills": [],
            })
        repo.record_audit(
            "account.registered",
            user["id"],
            "user",
            user["id"],
            {"role": user["role"]},
        )
        return _public_user(user)

    @app.post("/api/v1/auth/login", response_model=TokenResponse, tags=["authentication"])
    def login(payload: LoginRequest, request: Request) -> TokenResponse:
        repo: RepositoryType = request.app.state.repository
        user = repo.get_user_by_email(_normalize_email(payload.email))
        if (
            user is None
            or not user.get("active")
            or not user.get("consent")
            or not verify_password(payload.password, user.get("password_hash", ""))
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        repo.record_audit("auth.login", user["id"], "user", user["id"])
        token = create_access_token(user["id"], request.app.state.settings)
        return TokenResponse(
            access_token=token,
            expires_in=request.app.state.settings.access_token_minutes * 60,
        )

    @app.get("/api/v1/auth/me", tags=["authentication"])
    def who_am_i(user: dict[str, Any] = Depends(_require_authenticated_user)) -> dict[str, Any]:
        return _public_user(user)

    @app.delete("/api/v1/auth/me", status_code=status.HTTP_204_NO_CONTENT, tags=["authentication"])
    def delete_account(
        request: Request,
        user: dict[str, Any] = Depends(_require_authenticated_user),
    ) -> Response:
        repo: RepositoryType = request.app.state.repository
        user_id = str(user["id"])
        repo.record_audit("account.deleted", user_id, "user", user_id)
        repo.delete_candidate(user_id)
        repo.delete_user(user_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/api/v1/offers", tags=["offers"])
    def list_offers(
        request: Request,
        q: str | None = Query(default=None, max_length=200),
        city: str | None = Query(default=None, max_length=120),
        sector: str | None = Query(default=None, max_length=120),
        min_salary: int | None = Query(default=None, ge=0),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=100),
        user: dict[str, Any] = Depends(_require_authenticated_user),
    ) -> dict[str, Any]:
        items = request.app.state.repository.list_offers()
        if q:
            query_text = q.casefold()
            items = [
                offer for offer in items
                if query_text in " ".join(
                    str(offer.get(field) or "")
                    for field in ("title", "company", "description", "sector")
                ).casefold()
            ]
        if city:
            items = [offer for offer in items if str(offer.get("city") or "").casefold() == city.casefold()]
        if sector:
            items = [offer for offer in items if str(offer.get("sector") or "").casefold() == sector.casefold()]
        if min_salary is not None:
            items = [
                offer for offer in items
                if offer.get("salary_max_mad") is not None
                and float(offer["salary_max_mad"]) >= min_salary
            ]
        page_items = []
        for offer in items[offset:offset + limit]:
            public_offer = {key: value for key, value in offer.items() if key != "owner_id"}
            public_offer["can_apply"] = (
                user.get("role") == Role.candidate.value and bool(offer.get("owner_id"))
            )
            public_offer["application_mode"] = (
                "platform" if offer.get("owner_id") else "external"
            )
            page_items.append(public_offer)
        return {
            "items": page_items,
            "total": len(items),
            "offset": offset,
            "limit": limit,
        }

    @app.get("/api/v1/offers/refresh", tags=["offers"])
    def get_offer_refresh_status(
        request: Request,
        _user: dict[str, Any] = Depends(_require_authenticated_user),
    ) -> dict[str, Any]:
        with request.app.state.offer_refresh_lock:
            return dict(request.app.state.offer_refresh_state)

    @app.post(
        "/api/v1/offers/refresh",
        status_code=status.HTTP_202_ACCEPTED,
        tags=["offers"],
    )
    def refresh_offers(
        request: Request,
        force: bool = Query(default=False),
        _user: dict[str, Any] = Depends(_require_authenticated_user),
    ) -> dict[str, Any]:
        app_instance = request.app
        refresh_state = app_instance.state.offer_refresh_state
        with app_instance.state.offer_refresh_lock:
            if refresh_state["status"] == "running":
                return dict(refresh_state)
            finished_at = refresh_state.get("finished_at")
            if not force and finished_at:
                last_refresh = datetime.fromisoformat(finished_at)
                if (datetime.now(timezone.utc) - last_refresh).total_seconds() < 1800:
                    return dict(refresh_state)

            refresh_state.update({
                "status": "running",
                "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "finished_at": None,
                "error": None,
            })
            thread = Thread(
                target=_run_offer_refresh,
                args=(app_instance,),
                name="offer-catalog-refresh",
                daemon=True,
            )
            thread.start()
            return dict(refresh_state)

    @app.get("/api/v1/offers/{offer_id}", tags=["offers"])
    def get_offer(
        offer_id: str,
        request: Request,
        _user: dict[str, Any] = Depends(_require_authenticated_user),
    ) -> dict[str, Any]:
        offer = request.app.state.repository.get_offer(offer_id)
        if offer is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        return {key: value for key, value in offer.items() if key != "owner_id"}

    @app.get("/api/v1/candidates/me", tags=["candidates"])
    def get_my_candidate_profile(
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.candidate)),
    ) -> dict[str, Any]:
        candidate = request.app.state.repository.get_candidate(str(user["id"]))
        if candidate is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate profile not found")
        return _candidate_public(candidate)

    @app.post("/api/v1/candidates/me/extract-cv", tags=["candidates"])
    def extract_my_profile_from_cv(
        payload: CVProfileExtractRequest,
        _user: dict[str, Any] = Depends(require_roles(Role.candidate)),
    ) -> dict[str, Any]:
        try:
            content = base64.b64decode(payload.cv_base64, validate=True)
            text = extract_cv_text(payload.cv_filename, content)
            return extract_candidate_profile(text)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    @app.put("/api/v1/candidates/me", tags=["candidates"])
    def update_my_candidate_profile(
        payload: CandidateProfileUpdate,
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.candidate)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        existing = repo.get_candidate(str(user["id"])) or {}
        candidate = {
            key: value for key, value in existing.items() if key not in PERSONAL_FIELDS
        }
        candidate.update(payload.model_dump(exclude_unset=True))
        candidate.setdefault("created_at", existing.get("created_at"))
        candidate.update({
            "id": str(user["id"]),
            "source": "consented_user",
            "status": "active",
        })
        saved = repo.save_candidate(candidate)
        repo.record_audit("candidate.profile_updated", user["id"], "candidate", user["id"])
        return _candidate_public(saved)

    @app.get("/api/v1/candidates/me/applications", tags=["applications"])
    def list_my_applications(
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.candidate)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        applications = [
            item for item in repo.list_applications()
            if str(item.get("candidate_id")) == str(user["id"])
        ]
        results = []
        for application in applications:
            offer = repo.get_offer(str(application.get("offer_id")))
            results.append({
                key: value
                for key, value in application.items()
                if key not in {"cv_base64", "candidate_email", "recruiter_id"}
            } | {
                "offer": {
                    "id": offer.get("id"),
                    "title": offer.get("title"),
                    "company": offer.get("company"),
                } if offer else None
            })
        results.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return {"items": results, "total": len(results), "offset": 0, "limit": len(results)}

    @app.post(
        "/api/v1/offers/{offer_id}/apply",
        status_code=status.HTTP_201_CREATED,
        tags=["applications"],
    )
    def apply_to_offer(
        offer_id: str,
        payload: ApplicationCreate,
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.candidate)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        offer = repo.get_offer(offer_id)
        if offer is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        if not offer.get("owner_id"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cette annonce provient d’un site externe. Consultez le lien de la source pour postuler.",
            )

        filename = Path(payload.cv_filename.replace("\\", "/")).name
        extension = Path(filename).suffix.casefold()
        if extension not in {".pdf", ".docx"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Le CV doit être un fichier PDF ou DOCX.",
            )
        try:
            cv_bytes = base64.b64decode(payload.cv_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Le fichier CV transmis est invalide.",
            ) from exc
        if not cv_bytes or len(cv_bytes) > 5 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="La taille du CV doit être inférieure ou égale à 5 Mo.",
            )
        if extension == ".pdf" and not cv_bytes.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Le contenu du fichier ne correspond pas à un PDF.",
            )
        if extension == ".docx":
            try:
                with zipfile.ZipFile(io.BytesIO(cv_bytes)) as document:
                    valid_docx = "[Content_Types].xml" in document.namelist()
            except zipfile.BadZipFile as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Le contenu du fichier ne correspond pas à un DOCX.",
                ) from exc
            if not valid_docx:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Le contenu du fichier ne correspond pas à un DOCX.",
                )

        application = {
            "id": str(uuid4()),
            "offer_id": offer_id,
            "recruiter_id": str(offer["owner_id"]),
            "candidate_id": str(user["id"]),
            "candidate_email": user["email"],
            "cv_filename": filename,
            "cv_base64": payload.cv_base64,
            "status": "received",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            repo.create_application(application)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        repo.record_audit(
            "application.created",
            user["id"],
            "application",
            application["id"],
            {"offer_id": offer_id, "recruiter_id": offer["owner_id"]},
        )
        return {
            key: value
            for key, value in application.items()
            if key not in {"cv_base64", "candidate_email", "recruiter_id"}
        }

    @app.get("/api/v1/recruiter/offers", tags=["recruiter"])
    def list_recruiter_offers(
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.recruiter)),
    ) -> dict[str, Any]:
        items = [
            {key: value for key, value in offer.items() if key != "owner_id"}
            for offer in request.app.state.repository.list_offers()
            if str(offer.get("owner_id")) == str(user["id"])
        ]
        items.sort(key=lambda item: str(item.get("publication_date") or ""), reverse=True)
        return {"items": items, "total": len(items), "offset": 0, "limit": len(items)}

    @app.post(
        "/api/v1/recruiter/offers",
        status_code=status.HTTP_201_CREATED,
        tags=["recruiter"],
    )
    def create_recruiter_offer(
        payload: OfferCreate,
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.recruiter)),
    ) -> dict[str, Any]:
        offer = payload.model_dump()
        offer.update({
            "id": str(uuid4()),
            "owner_id": str(user["id"]),
            "source": "platform",
            "publication_date": datetime.now(timezone.utc).date().isoformat(),
        })
        request.app.state.repository.save_offer(offer)
        request.app.state.repository.record_audit(
            "offer.created", user["id"], "offer", offer["id"]
        )
        return {key: value for key, value in offer.items() if key != "owner_id"}

    @app.get("/api/v1/recruiter/applications", tags=["recruiter"])
    def list_recruiter_applications(
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.recruiter)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        applications = [
            item for item in repo.list_applications()
            if str(item.get("recruiter_id")) == str(user["id"])
        ]
        results = []
        for application in applications:
            candidate = repo.get_candidate(str(application.get("candidate_id"))) or {}
            offer = repo.get_offer(str(application.get("offer_id")))
            results.append({
                key: value for key, value in application.items() if key != "cv_base64"
            } | {
                "candidate": _candidate_public(candidate),
                "offer": {
                    "id": offer["id"],
                    "title": offer["title"],
                    "company": offer["company"],
                } if offer else None,
            })
        results.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return {"items": results, "total": len(results), "offset": 0, "limit": len(results)}

    @app.get(
        "/api/v1/recruiter/applications/{application_id}/cv",
        tags=["recruiter"],
    )
    def download_application_cv(
        application_id: str,
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.recruiter)),
    ) -> Response:
        application = request.app.state.repository.get_application(application_id)
        if application is None or str(application.get("recruiter_id")) != str(user["id"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
        try:
            content = base64.b64decode(application["cv_base64"], validate=True)
        except (KeyError, binascii.Error, ValueError) as exc:
            LOGGER.exception("Stored CV is invalid for application %s", application_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Stored CV is unavailable",
            ) from exc
        extension = Path(str(application.get("cv_filename") or "")).suffix.casefold()
        media_type = (
            "application/pdf"
            if extension == ".pdf"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        filename = quote(str(application.get("cv_filename") or "candidate-cv"))
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        )

    @app.get("/api/v1/candidates/search", tags=["candidates"])
    def search_candidates(
        request: Request,
        city: str | None = Query(default=None, max_length=120),
        role: str | None = Query(default=None, max_length=120),
        skill: str | None = Query(default=None, max_length=120),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=100),
        user: dict[str, Any] = Depends(require_roles(Role.recruiter)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        allowed_candidate_ids = {
            str(application.get("candidate_id"))
            for application in repo.list_applications()
            if str(application.get("recruiter_id")) == str(user["id"])
        }
        items = [
            item for item in repo.list_candidates()
            if item.get("status", "active") == "active"
            and str(item.get("id")) in allowed_candidate_ids
        ]
        if city:
            items = [item for item in items if str(item.get("city") or "").casefold() == city.casefold()]
        if role:
            items = [item for item in items if role.casefold() in str(item.get("role") or "").casefold()]
        if skill:
            items = [
                item for item in items
                if any(skill.casefold() == str(value).casefold() for value in item.get("skills", []))
            ]
        public_items = [_candidate_public(item) for item in items]
        return {
            "items": public_items[offset:offset + limit],
            "total": len(public_items),
            "offset": offset,
            "limit": limit,
        }

    @app.post("/api/v1/matching/offers/{offer_id}/me", tags=["matching"])
    def match_my_profile(
        offer_id: str,
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.candidate)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        offer = repo.get_offer(offer_id)
        candidate = repo.get_candidate(str(user["id"]))
        if offer is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        if candidate is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate profile not found")
        return score_match(offer, candidate)

    @app.post("/api/v1/matching/offers/{offer_id}/rank", tags=["matching"])
    def rank_for_offer(
        offer_id: str,
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        user: dict[str, Any] = Depends(require_roles(Role.recruiter)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        offer = repo.get_offer(offer_id)
        if offer is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        if str(offer.get("owner_id")) != str(user["id"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        applicant_ids = {
            str(application.get("candidate_id"))
            for application in repo.list_applications()
            if str(application.get("offer_id")) == offer_id
            and str(application.get("recruiter_id")) == str(user["id"])
        }
        candidates = [
            candidate for candidate in repo.list_candidates()
            if candidate.get("status", "active") == "active"
            and str(candidate.get("id")) in applicant_ids
        ]
        return {
            "offer_id": offer_id,
            "items": rank_candidates(offer, candidates, limit=limit),
            "total_candidates": len(candidates),
        }

    @app.get("/api/v1/analytics/summary", tags=["analytics"])
    def analytics_summary(
        request: Request,
        _user: dict[str, Any] = Depends(require_roles(Role.admin)),
    ) -> dict[str, Any]:
        return request.app.state.repository.dashboard_summary()

    @app.get("/api/v1/skills", tags=["skills"])
    def list_skills(
        request: Request,
        q: str | None = Query(default=None, max_length=120),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
        _user: dict[str, Any] = Depends(_require_authenticated_user),
    ) -> dict[str, Any]:
        skills = request.app.state.repository.list_skills()
        if q:
            skills = [
                skill for skill in skills
                if q.casefold() in skill["name"].casefold()
                or any(q.casefold() in alias.casefold() for alias in skill.get("aliases", []))
            ]
        return {
            "items": skills[offset:offset + limit],
            "total": len(skills),
            "offset": offset,
            "limit": limit,
        }

    @app.post("/api/v1/admin/skills", status_code=status.HTTP_201_CREATED, tags=["administration"])
    def create_skill(
        payload: SkillCreate,
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.admin)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        existing = repo.list_skills()
        names_and_aliases = {
            value.casefold()
            for skill in existing
            for value in [skill["name"], *skill.get("aliases", [])]
        }
        submitted = [payload.name, *payload.aliases]
        normalized_submitted = [value.strip() for value in submitted if value.strip()]
        if len(normalized_submitted) != len(submitted):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Skill names and aliases cannot be blank")
        if any(value.casefold() in names_and_aliases for value in normalized_submitted):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Skill name or alias already exists")
        skill = {
            "name": payload.name,
            "aliases": payload.aliases,
            "category": payload.category,
        }
        repo.save_skill(skill)
        repo.record_audit("skill.created", user["id"], "skill", skill["name"])
        return skill

    @app.patch("/api/v1/admin/skills/{skill_name}", tags=["administration"])
    def update_skill(
        skill_name: str,
        payload: SkillUpdate,
        request: Request,
        user: dict[str, Any] = Depends(require_roles(Role.admin)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        all_skills = repo.list_skills()
        skill = next(
            (item for item in all_skills if item["name"].casefold() == skill_name.casefold()),
            None,
        )
        if skill is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")
        own_values = {skill["name"].casefold(), *(alias.casefold() for alias in skill.get("aliases", []))}
        other_values = {
            value.casefold()
            for item in all_skills if item["name"].casefold() != skill_name.casefold()
            for value in [item["name"], *item.get("aliases", [])]
        }
        additions = [alias.strip() for alias in payload.aliases_to_add]
        if any(not alias for alias in additions):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Aliases cannot be blank")
        if any(alias.casefold() in other_values for alias in additions):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An alias is already assigned to another skill")
        skill["aliases"] = sorted(
            own_values | {alias.casefold() for alias in additions}
        )
        skill["aliases"] = [alias for alias in skill["aliases"] if alias != skill["name"].casefold()]
        if payload.category is not None:
            skill["category"] = payload.category
        repo.save_skill(skill)
        repo.record_audit("skill.updated", user["id"], "skill", skill["name"])
        return skill

    @app.get("/api/v1/admin/users", tags=["administration"])
    def list_users(
        request: Request,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=100),
        _user: dict[str, Any] = Depends(require_roles(Role.admin)),
    ) -> dict[str, Any]:
        users = request.app.state.repository.list_users()
        return {
            "items": [_public_user(user) for user in users[offset:offset + limit]],
            "total": len(users),
            "offset": offset,
            "limit": limit,
        }

    @app.post(
        "/api/v1/admin/users",
        status_code=status.HTTP_201_CREATED,
        tags=["administration"],
    )
    def create_user(
        payload: AdminUserCreate,
        request: Request,
        actor: dict[str, Any] = Depends(require_roles(Role.admin)),
    ) -> dict[str, Any]:
        if payload.consent is not True:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit consent is required to create an account",
            )
        repo: RepositoryType = request.app.state.repository
        try:
            created = repo.create_user(
                email=_normalize_email(payload.email),
                password=payload.password,
                role=payload.role.value,
                consent=True,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        repo.record_audit(
            "user.created_by_admin",
            actor["id"],
            "user",
            created["id"],
            {"role": created["role"]},
        )
        return _public_user(created)

    @app.patch("/api/v1/admin/users/{user_id}", tags=["administration"])
    def update_user(
        user_id: str,
        payload: AdminUserUpdate,
        request: Request,
        actor: dict[str, Any] = Depends(require_roles(Role.admin)),
    ) -> dict[str, Any]:
        repo: RepositoryType = request.app.state.repository
        updates = payload.model_dump(exclude_unset=True, exclude_none=True)
        if not updates:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="At least one field must be updated")
        current = repo.get_user(user_id)
        if current is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if user_id == actor["id"] and (
            updates.get("active") is False
            or updates.get("role", current.get("role")) != Role.admin.value
        ):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An administrator cannot disable or demote their own account")
        new_role = updates.get("role")
        if current.get("role") == Role.admin.value and (
            updates.get("active") is False
            or (new_role is not None and new_role != Role.admin.value)
        ):
            other_active_admins = [
                item for item in repo.list_users()
                if item.get("id") != user_id
                and item.get("role") == Role.admin.value
                and item.get("active")
            ]
            if not other_active_admins:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot disable or demote the last active administrator")
        if isinstance(updates.get("role"), Role):
            updates["role"] = updates["role"].value
        updated = repo.update_user(user_id, updates)
        if updated is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        repo.record_audit("user.updated", actor["id"], "user", user_id, {"fields": sorted(updates)})
        return _public_user(updated)

    @app.get("/api/v1/admin/audit", tags=["administration"])
    def list_audit(
        request: Request,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=200),
        _user: dict[str, Any] = Depends(require_roles(Role.admin)),
    ) -> dict[str, Any]:
        events = sorted(
            request.app.state.repository.list_audit(),
            key=lambda event: str(event.get("timestamp") or ""),
            reverse=True,
        )
        return {
            "items": events[offset:offset + limit],
            "total": len(events),
            "offset": offset,
            "limit": limit,
        }

    return app


app = create_app()
