from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DemoAccount:
    email: str
    password: str
    role: str


@dataclass(frozen=True)
class Settings:
    project_root: Path
    jwt_secret_key: str
    jwt_issuer: str = "job-market-intelligence"
    access_token_minutes: int = 60
    allowed_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    allow_localhost_dev_origins: bool = False
    storage_backend: str = "json"
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_database: str = "job_market"
    seed_demo_users: bool = False
    demo_accounts: tuple[DemoAccount, ...] = ()
    offers_path: Path | None = None
    candidates_path: Path | None = None
    candidate_profiles_path: Path | None = None
    users_path: Path | None = None
    skills_path: Path | None = None
    audit_path: Path | None = None
    training_report_path: Path | None = None
    applications_path: Path | None = None
    recruiter_offers_path: Path | None = None
    admin_invite_code: str | None = None

    @classmethod
    def from_env(cls, project_root: Path | None = None) -> Settings:
        root = Path(os.getenv("JOB_MARKET_ROOT", str(project_root or Path(__file__).resolve().parents[1]))).resolve()
        secret_key = os.getenv("JWT_SECRET_KEY", "").strip()
        environment = os.getenv("APP_ENV", "development").strip().casefold()
        if not secret_key:
            if environment == "production":
                raise RuntimeError("JWT_SECRET_KEY must be configured in production")
            secret_key = secrets.token_urlsafe(48)
            LOGGER.warning(
                "JWT_SECRET_KEY is unset; using an ephemeral development key. "
                "Set a stable secret to preserve login sessions across restarts."
            )
        if environment == "production" and (
            len(secret_key) < 32 or "replace_with" in secret_key.casefold()
        ):
            raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters in production")

        origins = tuple(
            origin.strip()
            for origin in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            ).split(",")
            if origin.strip()
        )
        if not origins or "*" in origins:
            raise ValueError("CORS_ORIGINS must contain explicit origins and cannot use '*'")

        accounts = []
        account_settings = (
            ("DEMO_CANDIDATE_EMAIL", "DEMO_CANDIDATE_PASSWORD", "candidate"),
            ("DEMO_RECRUITER_EMAIL", "DEMO_RECRUITER_PASSWORD", "recruiter"),
            ("DEMO_ADMIN_EMAIL", "DEMO_ADMIN_PASSWORD", "admin"),
        )
        for email_key, password_key, role in account_settings:
            email = os.getenv(email_key, "").strip().casefold()
            password = os.getenv(password_key, "")
            if email and password:
                accounts.append(DemoAccount(email=email, password=password, role=role))
            elif email or password:
                raise ValueError(f"{email_key} and {password_key} must be configured together")

        return cls(
            project_root=root,
            jwt_secret_key=secret_key,
            jwt_issuer=os.getenv("JWT_ISSUER", "job-market-intelligence"),
            access_token_minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "60")),
            allowed_origins=origins,
            allow_localhost_dev_origins=environment == "development",
            storage_backend=os.getenv("STORAGE_BACKEND", "json").strip().casefold(),
            mongo_uri=os.getenv("MONGO_URI", "mongodb://localhost:27017"),
            mongo_database=os.getenv("MONGO_DATABASE", "job_market"),
            seed_demo_users=os.getenv("SEED_DEMO_USERS", "false").strip().casefold() == "true",
            demo_accounts=tuple(accounts),
            offers_path=root / "data_lake" / "processed" / "offers_clean.json",
            candidates_path=root / "data_lake" / "candidates" / "synthetic_candidates.json",
            candidate_profiles_path=root / "data_lake" / "processed" / "api_candidate_profiles.json",
            users_path=root / "data_lake" / "processed" / "api_users.json",
            skills_path=root / "data_lake" / "processed" / "api_skills.json",
            audit_path=root / "data_lake" / "processed" / "api_audit.json",
            training_report_path=root / "ml" / "artifacts" / "training_report.json",
            applications_path=root / "data_lake" / "processed" / "api_applications.json",
            recruiter_offers_path=root / "data_lake" / "processed" / "api_recruiter_offers.json",
            admin_invite_code=os.getenv("ADMIN_INVITE_CODE", "").strip() or None,
        )
