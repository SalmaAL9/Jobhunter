from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from api.config import Settings
from api.security import hash_password
from nlp.skills_catalog import SKILL_ALIASES

LOGGER = logging.getLogger(__name__)
PERSONAL_FIELDS = {"name", "email", "phone", "address", "cv"}


def _read_json(path: Path | None, default: Any) -> Any:
    if path is None:
        raise RuntimeError("Repository path is not configured")
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON data file: {path}") from exc


def _category_for_skill(skill: str) -> str:
    lowered = skill.casefold()
    if lowered in {"python", "java", "javascript", "typescript", "go", "c++", "c#"}:
        return "language"
    if lowered in {"postgresql", "mongodb", "snowflake", "bigquery", "sql"}:
        return "database"
    if lowered in {"aws", "azure", "gcp", "docker", "kubernetes"}:
        return "cloud_devops"
    if lowered in {"spark", "pandas", "kafka", "airflow", "etl", "machine learning", "nlp"}:
        return "data"
    if lowered in {"git", "linux", "excel", "power bi", "tableau"}:
        return "tools"
    return "framework_or_other"


class JsonRepository:
    """Single-process JSON repository for local demos and API tests."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.RLock()
        self._offers = _read_json(settings.offers_path, [])
        self._recruiter_offers_path = settings.recruiter_offers_path or (
            settings.project_root / "data_lake" / "processed" / "api_recruiter_offers.json"
        )
        self._recruiter_offers = _read_json(self._recruiter_offers_path, [])
        self._candidates = _read_json(settings.candidates_path, [])
        self._candidate_profiles_path = settings.candidate_profiles_path or (
            settings.project_root / "data_lake" / "processed" / "api_candidate_profiles.json"
        )
        self._candidate_profiles = _read_json(self._candidate_profiles_path, [])
        legacy_profiles = [
            candidate for candidate in self._candidates
            if candidate.get("source") == "consented_user"
        ]
        if legacy_profiles:
            profiles_by_id = {
                str(candidate.get("id")): candidate
                for candidate in legacy_profiles
            }
            profiles_by_id.update({
                str(candidate.get("id")): candidate
                for candidate in self._candidate_profiles
            })
            self._candidate_profiles = list(profiles_by_id.values())
            self._candidates = [
                candidate for candidate in self._candidates
                if candidate.get("source") != "consented_user"
            ]
            self._atomic_write(settings.candidates_path, self._candidates)
            self._atomic_write(
                self._candidate_profiles_path,
                self._candidate_profiles,
            )
        self._applications_path = settings.applications_path or (
            settings.project_root / "data_lake" / "processed" / "api_applications.json"
        )

    @staticmethod
    def _atomic_write(path: Path | None, payload: Any) -> None:
        if path is None:
            raise RuntimeError("Repository path is not configured")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        temporary_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary_path.replace(path)

    def list_offers(self) -> list[dict[str, Any]]:
        return [*self._offers, *self._recruiter_offers]

    def replace_catalog_offers(self, offers: list[dict[str, Any]]) -> None:
        with self._lock:
            self._offers = [dict(offer) for offer in offers]
            self._atomic_write(self.settings.offers_path, self._offers)

    def get_offer(self, offer_id: str) -> dict[str, Any] | None:
        return next(
            (offer for offer in self.list_offers() if str(offer.get("id")) == offer_id),
            None,
        )

    def save_offer(self, offer: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for index, existing in enumerate(self._recruiter_offers):
                if str(existing.get("id")) == str(offer["id"]):
                    self._recruiter_offers[index] = dict(offer)
                    break
            else:
                self._recruiter_offers.append(dict(offer))
            self._atomic_write(self._recruiter_offers_path, self._recruiter_offers)
        return dict(offer)

    def list_candidates(self) -> list[dict[str, Any]]:
        candidates_by_id = {
            str(candidate["id"]): candidate
            for candidate in self._candidates
            if candidate.get("id") is not None
        }
        candidates_by_id.update({
            str(candidate["id"]): candidate
            for candidate in self._candidate_profiles
            if candidate.get("id") is not None
        })
        return list(candidates_by_id.values())

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        profile = next(
            (
                candidate for candidate in self._candidate_profiles
                if str(candidate.get("id")) == candidate_id
            ),
            None,
        )
        if profile is not None:
            return profile
        return next(
            (candidate for candidate in self._candidates if str(candidate.get("id")) == candidate_id),
            None,
        )

    def save_candidate(self, candidate: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            updated = False
            for index, existing in enumerate(self._candidate_profiles):
                if str(existing.get("id")) == str(candidate["id"]):
                    self._candidate_profiles[index] = dict(candidate)
                    updated = True
                    break
            if not updated:
                self._candidate_profiles.append(dict(candidate))
            self._atomic_write(
                self._candidate_profiles_path,
                self._candidate_profiles,
            )
        return dict(candidate)

    def list_applications(self) -> list[dict[str, Any]]:
        return _read_json(self._applications_path, [])

    def get_application(self, application_id: str) -> dict[str, Any] | None:
        return next(
            (item for item in self.list_applications() if str(item.get("id")) == application_id),
            None,
        )

    def create_application(self, application: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            applications = self.list_applications()
            if any(
                item.get("offer_id") == application.get("offer_id")
                and item.get("candidate_id") == application.get("candidate_id")
                for item in applications
            ):
                raise ValueError("Candidate has already applied to this offer")
            applications.append(dict(application))
            self._atomic_write(self._applications_path, applications)
        return dict(application)

    def _delete_applications(self, predicate: Callable[[dict[str, Any]], bool]) -> None:
        applications = self.list_applications()
        remaining = [item for item in applications if not predicate(item)]
        if len(remaining) != len(applications):
            self._atomic_write(self._applications_path, remaining)

    def delete_candidate(self, candidate_id: str) -> bool:
        with self._lock:
            original_synthetic_count = len(self._candidates)
            self._candidates = [
                candidate for candidate in self._candidates
                if str(candidate.get("id")) != candidate_id
            ]
            deleted_synthetic = len(self._candidates) != original_synthetic_count
            if deleted_synthetic:
                self._atomic_write(self.settings.candidates_path, self._candidates)
            original_profile_count = len(self._candidate_profiles)
            self._candidate_profiles = [
                candidate for candidate in self._candidate_profiles
                if str(candidate.get("id")) != candidate_id
            ]
            deleted_profile = len(self._candidate_profiles) != original_profile_count
            if deleted_profile:
                self._atomic_write(
                    self._candidate_profiles_path,
                    self._candidate_profiles,
                )
            self._delete_applications(lambda item: item.get("candidate_id") == candidate_id)
            return deleted_synthetic or deleted_profile

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        users = _read_json(self.settings.users_path, [])
        return next((user for user in users if user.get("email") == email), None)

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        users = _read_json(self.settings.users_path, [])
        return next((user for user in users if str(user.get("id")) == user_id), None)

    def create_user(
        self,
        email: str,
        password: str,
        role: str,
        consent: bool,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            users = _read_json(self.settings.users_path, [])
            if any(user.get("email") == email for user in users):
                raise ValueError("An account with this email already exists")
            now = datetime.now(timezone.utc).isoformat()
            user = {
                "id": user_id or str(uuid4()),
                "email": email,
                "password_hash": hash_password(password),
                "role": role,
                "active": True,
                "consent": bool(consent),
                "consent_at": now if consent else None,
                "created_at": now,
            }
            users.append(user)
            self._atomic_write(self.settings.users_path, users)
        return user

    def update_user(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            users = _read_json(self.settings.users_path, [])
            user = next((item for item in users if str(item.get("id")) == user_id), None)
            if user is None:
                return None
            user.update(updates)
            user["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._atomic_write(self.settings.users_path, users)
            return user

    def delete_user(self, user_id: str) -> bool:
        with self._lock:
            users = _read_json(self.settings.users_path, [])
            user = next((item for item in users if str(item.get("id")) == user_id), None)
            remaining = [user for user in users if str(user.get("id")) != user_id]
            if len(remaining) == len(users):
                return False
            self._atomic_write(self.settings.users_path, remaining)
            if user and user.get("role") == "recruiter":
                removed_offer_ids = {
                    str(item.get("id"))
                    for item in self._recruiter_offers
                    if str(item.get("owner_id")) == user_id
                }
                self._recruiter_offers = [
                    item for item in self._recruiter_offers
                    if str(item.get("owner_id")) != user_id
                ]
                self._atomic_write(self._recruiter_offers_path, self._recruiter_offers)
                self._delete_applications(
                    lambda item: str(item.get("offer_id")) in removed_offer_ids
                )
            return True

    def list_users(self) -> list[dict[str, Any]]:
        return _read_json(self.settings.users_path, [])

    def seed_demo_users(self) -> None:
        for account in self.settings.demo_accounts:
            if self.get_user_by_email(account.email):
                continue
            self.create_user(
                account.email, account.password, account.role, consent=True
            )
            LOGGER.info("Seeded demo account for role %s", account.role)

    def record_audit(
        self,
        action: str,
        actor_id: str | None,
        resource_type: str,
        resource_id: str | None,
        details: dict[str, Any] | None = None,
    ) -> None:
        event = {
            "id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor_id": actor_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "details": details or {},
        }
        with self._lock:
            events = _read_json(self.settings.audit_path, [])
            events.append(event)
            self._atomic_write(self.settings.audit_path, events)

    def list_audit(self) -> list[dict[str, Any]]:
        return _read_json(self.settings.audit_path, [])

    def list_skills(self) -> list[dict[str, Any]]:
        custom = _read_json(self.settings.skills_path, [])
        overrides = {item["name"].casefold(): item for item in custom}
        skills = []
        for name, aliases in SKILL_ALIASES.items():
            record = overrides.get(name.casefold(), {
                "name": name,
                "aliases": list(aliases),
                "category": _category_for_skill(name),
            })
            skills.append(record)
        known = {item["name"].casefold() for item in skills}
        skills.extend(item for item in custom if item["name"].casefold() not in known)
        return sorted(skills, key=lambda skill: skill["name"].casefold())

    def save_skill(self, skill: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            skills = _read_json(self.settings.skills_path, [])
            existing_index = next(
                (
                    index for index, item in enumerate(skills)
                    if item["name"].casefold() == skill["name"].casefold()
                ),
                None,
            )
            if existing_index is None:
                skills.append(skill)
            else:
                skills[existing_index] = skill
            self._atomic_write(self.settings.skills_path, skills)
        return skill

    def dashboard_summary(self) -> dict[str, Any]:
        report = _read_json(self.settings.training_report_path, {})
        from ml.market_analysis import summarize_market

        summary = summarize_market(self.list_offers())
        return {
            "market": summary,
            "forecast": report.get("skill_demand_forecast", {}),
            "clusters": report.get("clustering", {}).get("clusters", []),
            "model_evaluation": {
                "classification": report.get("classification", {}).get("cross_validation", {}),
                "salary_regression": report.get("salary_regression", {}).get("metrics", {}),
            },
        }


class MongoRepository(JsonRepository):
    """Mongo-backed implementation using the same API repository contract."""

    def __init__(self, settings: Settings, uri: str, database_name: str):
        try:
            from pymongo import ASCENDING, MongoClient
            from pymongo.errors import DuplicateKeyError
        except ImportError as exc:
            raise RuntimeError("STORAGE_BACKEND=mongo requires pymongo") from exc
        self.settings = settings
        self._lock = threading.RLock()
        self._client = MongoClient(uri, serverSelectionTimeoutMS=3000)
        self._duplicate_key_error = DuplicateKeyError
        self._client.admin.command("ping")
        self._database = self._client[database_name]
        self._offers_collection = self._database["offers"]
        self._users_collection = self._database["users"]
        self._skills_collection = self._database["skills"]
        self._audit_collection = self._database["audit_logs"]
        self._matching_collection = self._database["matchings"]
        self._applications_collection = self._database["applications"]
        self._migrate_candidate_collection(ASCENDING)
        self._offers_collection.create_index([("city", ASCENDING), ("sector", ASCENDING)])
        self._users_collection.create_index([
            ("candidate_profile.city", ASCENDING),
            ("candidate_profile.role", ASCENDING),
        ])
        self._users_collection.create_index([("candidate_profile.skills", ASCENDING)])
        self._skills_collection.create_index("name", unique=True)
        self._applications_collection.create_index(
            [("offer_id", ASCENDING), ("candidate_id", ASCENDING)], unique=True
        )
        self._seed_data_if_empty()

    def _migrate_candidate_collection(self, ascending: int) -> None:
        self._users_collection.update_many(
            {"record_type": {"$exists": False}, "email": {"$exists": True}},
            {"$set": {"record_type": "account"}},
        )
        for name, options in self._users_collection.index_information().items():
            if (
                options.get("key") == [("email", ascending)]
                and options.get("unique")
                and options.get("partialFilterExpression") != {"record_type": "account"}
            ):
                self._users_collection.drop_index(name)
        self._users_collection.create_index(
            "email",
            unique=True,
            partialFilterExpression={"record_type": "account"},
        )
        self._users_collection.create_index([
            ("record_type", ascending),
            ("id", ascending),
        ])

        if "candidates" not in self._database.list_collection_names():
            return

        legacy_candidates = self._database["candidates"]
        for document in legacy_candidates.find({}):
            candidate = self._clean(document)
            candidate_id = str(candidate.get("id") or "").strip()
            if not candidate_id:
                raise RuntimeError(
                    "Cannot migrate candidate without an id; the candidates collection was kept."
                )
            candidate["id"] = candidate_id
            account = self._users_collection.find_one({
                "record_type": "account",
                "id": candidate_id,
                "role": "candidate",
            })
            if account and candidate.get("source") != "synthetic":
                self._users_collection.update_one(
                    {"_id": account["_id"]},
                    {"$set": {"candidate_profile": candidate}},
                )
            else:
                self._store_candidate_profile(candidate)

        legacy_candidates.drop()

    def _seed_data_if_empty(self) -> None:
        if self._offers_collection.count_documents({}) == 0:
            offers = _read_json(self.settings.offers_path, [])
            if offers:
                self._offers_collection.insert_many(offers)
        if self._users_collection.count_documents({"record_type": "candidate_profile"}) == 0:
            candidates = _read_json(self.settings.candidates_path, [])
            for candidate in candidates:
                self._store_candidate_profile(candidate)

    @staticmethod
    def _clean(document: dict[str, Any] | None) -> dict[str, Any] | None:
        if document is None:
            return None
        document.pop("_id", None)
        return document

    @classmethod
    def _clean_many(cls, documents: Any) -> list[dict[str, Any]]:
        cleaned: list[dict[str, Any]] = []
        for document in documents:
            item = cls._clean(document)
            if item is not None:
                cleaned.append(item)
        return cleaned

    def _store_candidate_profile(self, candidate: dict[str, Any]) -> None:
        candidate_id = str(candidate.get("id") or "").strip()
        if not candidate_id:
            raise ValueError("Candidate profile must have an id")
        profile = dict(candidate)
        profile["id"] = candidate_id
        self._users_collection.replace_one(
            {"record_type": "candidate_profile", "id": candidate_id},
            {
                "id": candidate_id,
                "record_type": "candidate_profile",
                "candidate_profile": profile,
            },
            upsert=True,
        )

    def list_offers(self) -> list[dict[str, Any]]:
        return self._clean_many(self._offers_collection.find({}))

    def replace_catalog_offers(self, offers: list[dict[str, Any]]) -> None:
        with self._lock:
            self._offers_collection.delete_many({"owner_id": {"$exists": False}})
            if offers:
                self._offers_collection.insert_many([dict(offer) for offer in offers])

    def get_offer(self, offer_id: str) -> dict[str, Any] | None:
        return self._clean(self._offers_collection.find_one({"id": offer_id}))

    def save_offer(self, offer: dict[str, Any]) -> dict[str, Any]:
        self._offers_collection.replace_one({"id": offer["id"]}, offer, upsert=True)
        return dict(offer)

    def list_candidates(self) -> list[dict[str, Any]]:
        candidates_by_id: dict[str, dict[str, Any]] = {}
        account_profiles = self._users_collection.find({
            "record_type": "account",
            "role": "candidate",
            "candidate_profile": {"$exists": True},
        })
        for document in account_profiles:
            profile = document.get("candidate_profile")
            if isinstance(profile, dict) and profile.get("id") is not None:
                candidates_by_id[str(profile["id"])] = dict(profile)
        profile_documents = self._users_collection.find({
            "record_type": "candidate_profile",
        })
        for document in profile_documents:
            profile = document.get("candidate_profile")
            if isinstance(profile, dict) and profile.get("id") is not None:
                candidates_by_id.setdefault(str(profile["id"]), dict(profile))
        return list(candidates_by_id.values())

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        account = self._users_collection.find_one({
            "record_type": "account",
            "id": candidate_id,
            "role": "candidate",
            "candidate_profile": {"$exists": True},
        })
        if account:
            return dict(account["candidate_profile"])
        document = self._users_collection.find_one({
            "record_type": "candidate_profile",
            "id": candidate_id,
        })
        if document is None:
            return None
        return dict(document["candidate_profile"])

    def list_applications(self) -> list[dict[str, Any]]:
        return self._clean_many(self._applications_collection.find({}))

    def get_application(self, application_id: str) -> dict[str, Any] | None:
        return self._clean(
            self._applications_collection.find_one({"id": application_id})
        )

    def create_application(self, application: dict[str, Any]) -> dict[str, Any]:
        try:
            self._applications_collection.insert_one(dict(application))
        except self._duplicate_key_error as exc:
            raise ValueError("Candidate has already applied to this offer") from exc
        return dict(application)

    def save_candidate(self, candidate: dict[str, Any]) -> dict[str, Any]:
        profile = dict(candidate)
        profile["id"] = str(profile["id"])
        account = self._users_collection.find_one({
            "record_type": "account",
            "id": profile["id"],
            "role": "candidate",
        })
        if account:
            self._users_collection.update_one(
                {"_id": account["_id"]},
                {"$set": {"candidate_profile": profile}},
            )
        else:
            self._store_candidate_profile(profile)
        return profile

    def delete_candidate(self, candidate_id: str) -> bool:
        account = self._users_collection.find_one({
            "record_type": "account",
            "id": candidate_id,
            "role": "candidate",
            "candidate_profile": {"$exists": True},
        })
        if account:
            deleted = self._users_collection.update_one(
                {"_id": account["_id"]},
                {"$unset": {"candidate_profile": ""}},
            ).modified_count > 0
        else:
            deleted = self._users_collection.delete_one({
                "record_type": "candidate_profile",
                "id": candidate_id,
            }).deleted_count > 0
        self._applications_collection.delete_many({"candidate_id": candidate_id})
        return deleted

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        return self._clean(self._users_collection.find_one({
            "record_type": "account",
            "email": email,
        }))

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        return self._clean(self._users_collection.find_one({
            "record_type": "account",
            "id": user_id,
        }))

    def create_user(
        self,
        email: str,
        password: str,
        role: str,
        consent: bool,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        user = {
            "id": user_id or str(uuid4()),
            "record_type": "account",
            "email": email,
            "password_hash": hash_password(password),
            "role": role,
            "active": True,
            "consent": bool(consent),
            "consent_at": now if consent else None,
            "created_at": now,
        }
        try:
            self._users_collection.insert_one(dict(user))
        except self._duplicate_key_error as exc:
            raise ValueError("An account with this email already exists") from exc
        return user

    def update_user(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._users_collection.update_one(
            {"record_type": "account", "id": user_id},
            {"$set": updates},
        )
        return self.get_user(user_id)

    def delete_user(self, user_id: str) -> bool:
        user = self.get_user(user_id)
        deleted = self._users_collection.delete_one({
            "record_type": "account",
            "id": user_id,
        }).deleted_count > 0
        if user and user.get("role") == "recruiter":
            owned_offers = list(self._offers_collection.find({"owner_id": user_id}, {"id": 1}))
            offer_ids = [str(offer["id"]) for offer in owned_offers]
            self._offers_collection.delete_many({"owner_id": user_id})
            self._applications_collection.delete_many({"offer_id": {"$in": offer_ids}})
        return deleted

    def list_users(self) -> list[dict[str, Any]]:
        return self._clean_many(
            self._users_collection.find({"record_type": "account"})
        )

    def seed_demo_users(self) -> None:
        for account in self.settings.demo_accounts:
            if self.get_user_by_email(account.email):
                continue
            self.create_user(account.email, account.password, account.role, consent=True)
            LOGGER.info("Seeded demo account for role %s", account.role)

    def record_audit(
        self,
        action: str,
        actor_id: str | None,
        resource_type: str,
        resource_id: str | None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._audit_collection.insert_one({
            "id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor_id": actor_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "details": details or {},
        })

    def list_audit(self) -> list[dict[str, Any]]:
        return self._clean_many(self._audit_collection.find({}))

    def list_skills(self) -> list[dict[str, Any]]:
        custom = self._clean_many(self._skills_collection.find({}))
        overrides = {item["name"].casefold(): item for item in custom}
        skills = []
        for name, aliases in SKILL_ALIASES.items():
            skills.append(overrides.get(name.casefold(), {
                "name": name,
                "aliases": list(aliases),
                "category": _category_for_skill(name),
            }))
        known = {item["name"].casefold() for item in skills}
        skills.extend(item for item in custom if item["name"].casefold() not in known)
        return sorted(skills, key=lambda skill: skill["name"].casefold())

    def save_skill(self, skill: dict[str, Any]) -> dict[str, Any]:
        self._skills_collection.replace_one(
            {"name": skill["name"]}, skill, upsert=True
        )
        return skill

    def dashboard_summary(self) -> dict[str, Any]:
        report = _read_json(self.settings.training_report_path, {})
        from ml.market_analysis import summarize_market

        summary = summarize_market(self.list_offers())
        return {
            "market": summary,
            "forecast": report.get("skill_demand_forecast", {}),
            "clusters": report.get("clustering", {}).get("clusters", []),
            "model_evaluation": {
                "classification": report.get("classification", {}).get("cross_validation", {}),
                "salary_regression": report.get("salary_regression", {}).get("metrics", {}),
            },
        }

    def close(self) -> None:
        self._client.close()


def create_repository(
    settings: Settings,
    storage_backend: str,
    mongo_uri: str,
    mongo_db: str,
) -> JsonRepository | MongoRepository:
    if storage_backend == "json":
        return JsonRepository(settings)
    if storage_backend == "mongo":
        return MongoRepository(settings, mongo_uri, mongo_db)
    raise ValueError("STORAGE_BACKEND must be either 'json' or 'mongo'")
