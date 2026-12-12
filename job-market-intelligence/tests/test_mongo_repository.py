from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest
from pymongo import MongoClient

from api.config import Settings
from api.repository import MongoRepository


@pytest.mark.skipif(
    not os.getenv("MONGO_TEST_URI"),
    reason="Set MONGO_TEST_URI to run MongoDB repository integration tests",
)
def test_mongo_migrates_candidate_profiles_into_users(tmp_path: Path):
    uri = os.environ["MONGO_TEST_URI"]
    database_name = f"job_market_test_{uuid4().hex}"
    client = MongoClient(uri, serverSelectionTimeoutMS=3000)
    client.admin.command("ping")
    database = client[database_name]
    account = {
        "id": "candidate-account",
        "email": "candidate@example.test",
        "password_hash": "preserved-hash",
        "role": "candidate",
        "active": True,
        "consent": True,
    }
    real_profile = {
        "id": "candidate-account",
        "source": "consented_user",
        "city": "Rabat",
        "skills": ["Python"],
    }
    synthetic_profile = {
        "id": "synthetic-candidate",
        "source": "synthetic",
        "city": "Casablanca",
        "skills": ["SQL"],
    }
    database["users"].insert_one(account)
    database["users"].create_index("email", unique=True)
    database["candidates"].insert_many([
        dict(real_profile),
        dict(synthetic_profile),
    ])

    candidates_path = tmp_path / "candidates.json"
    candidates_path.write_text("[]", encoding="utf-8")
    settings = Settings(
        project_root=tmp_path,
        jwt_secret_key="test-signing-key-that-is-at-least-32-characters",
        offers_path=tmp_path / "offers.json",
        candidates_path=candidates_path,
        candidate_profiles_path=tmp_path / "candidate-profiles.json",
        users_path=tmp_path / "users.json",
        skills_path=tmp_path / "skills.json",
        audit_path=tmp_path / "audit.json",
        training_report_path=tmp_path / "missing-report.json",
        applications_path=tmp_path / "applications.json",
        recruiter_offers_path=tmp_path / "recruiter-offers.json",
    )

    try:
        repository = MongoRepository(settings, uri, database_name)
        assert "candidates" not in database.list_collection_names()
        assert len(repository.list_users()) == 1
        assert repository.get_user("candidate-account")["password_hash"] == "preserved-hash"
        assert repository.get_candidate("candidate-account") == real_profile
        assert repository.get_candidate("synthetic-candidate") == synthetic_profile
        assert len(repository.list_candidates()) == 2

        updated_profile = {**real_profile, "city": "Marrakech"}
        repository.save_candidate(updated_profile)
        assert repository.get_candidate("candidate-account") == updated_profile

        assert repository.delete_candidate("synthetic-candidate")
        assert repository.get_candidate("synthetic-candidate") is None
        assert repository.get_user("candidate-account") is not None
        repository.close()
    finally:
        client.drop_database(database_name)
        client.close()
