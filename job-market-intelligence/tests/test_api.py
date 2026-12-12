from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from api.config import Settings
from api.cv_parser import extract_candidate_profile
from api.main import create_app
from api.repository import JsonRepository
from ml import matching


@pytest.fixture
def api_context(tmp_path: Path) -> tuple[TestClient, JsonRepository, dict[str, str]]:
    offers_path = tmp_path / "offers.json"
    candidates_path = tmp_path / "candidates.json"
    offers_path.write_text(json.dumps([
        {
            "id": "offer-1",
            "title": "Data Engineer",
            "company": "Demo Company",
            "city": "Rabat",
            "region": "Rabat-Salé-Kénitra",
            "sector": "Tech",
            "contract_type": "CDI",
            "salary_min_mad": 15000,
            "salary_max_mad": 22000,
            "experience_years": 2,
            "education_level": "Bac+5",
            "languages": ["Français"],
            "skills": ["Python", "SQL"],
            "required_skills": ["Python"],
            "optional_skills": ["SQL"],
            "description": "Python SQL data pipelines",
        }
    ]), encoding="utf-8")
    candidates_path.write_text("[]", encoding="utf-8")
    settings = Settings(
        project_root=tmp_path,
        jwt_secret_key="test-signing-key-that-is-at-least-32-characters",
        allow_localhost_dev_origins=True,
        seed_demo_users=False,
        offers_path=offers_path,
        candidates_path=candidates_path,
        candidate_profiles_path=tmp_path / "candidate-profiles.json",
        users_path=tmp_path / "users.json",
        skills_path=tmp_path / "skills.json",
        audit_path=tmp_path / "audit.json",
        training_report_path=tmp_path / "missing-report.json",
        applications_path=tmp_path / "applications.json",
        admin_invite_code="Test-admin-invitation-2026",
    )
    repository = JsonRepository(settings)
    identities: dict[str, str] = {}
    for role in ("candidate", "recruiter", "admin"):
        email = f"{role}@example.test"
        password = f"Demo-{role}-password-2026!"
        user = repository.create_user(email, password, role, consent=True)
        identities[role] = f"{email}|{password}|{user['id']}"
    app = create_app(settings=settings, repository=repository)
    return TestClient(app), repository, identities


def _login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def _identity_parts(identity: str) -> tuple[str, str, str]:
    email, password, user_id = identity.split("|")
    return email, password, user_id


def test_default_cors_allows_vite_loopback_origin(api_context):
    client, _, _ = api_context

    response = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_development_cors_allows_localhost_dev_port_but_not_external_origins(api_context):
    client, _, _ = api_context

    local_response = client.options(
        "/api/v1/auth/register",
        headers={
            "Origin": "http://localhost:5179",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    external_response = client.options(
        "/api/v1/auth/register",
        headers={
            "Origin": "http://example.test",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert local_response.status_code == 200
    assert local_response.headers["access-control-allow-origin"] == "http://localhost:5179"
    assert external_response.status_code == 400


def test_registration_requires_consent_and_self_service_deletion(api_context, monkeypatch):
    client, repository, _ = api_context
    monkeypatch.setattr(matching, "_get_local_embedder", lambda _model_name: None)
    rejected = client.post(
        "/api/v1/auth/register",
        json={"email": "new@example.test", "password": "Candidate-Password-2026!", "consent": False},
    )
    assert rejected.status_code == 400

    created = client.post(
        "/api/v1/auth/register",
        json={"email": "new@example.test", "password": "Candidate-Password-2026!", "consent": True},
    )
    assert created.status_code == 201
    assert "password_hash" not in created.json()
    assert created.json()["role"] == "candidate"
    token = _login(client, "new@example.test", "Candidate-Password-2026!")
    headers = {"Authorization": f"Bearer {token}"}

    profile = client.put(
        "/api/v1/candidates/me",
        headers=headers,
        json={
            "city": "Rabat",
            "region": "Rabat-Salé-Kénitra",
            "role": "Data Engineer",
            "experience_years": 3,
            "education_level": "Bac+5",
            "languages": ["Français", "Anglais"],
            "skills": ["Python", "SQL"],
        },
    )
    assert profile.status_code == 200
    assert profile.json()["id"] == created.json()["id"]
    assert json.loads(repository.settings.candidates_path.read_text(encoding="utf-8")) == []
    assert json.loads(
        repository.settings.candidate_profiles_path.read_text(encoding="utf-8")
    )[0]["id"] == created.json()["id"]
    match = client.post("/api/v1/matching/offers/offer-1/me", headers=headers)
    assert match.status_code == 200
    assert 0 <= match.json()["score"] <= 100
    assert match.json()["coverage"] == 80

    deleted = client.delete("/api/v1/auth/me", headers=headers)
    assert deleted.status_code == 204
    assert repository.get_user(created.json()["id"]) is None
    assert repository.get_candidate(created.json()["id"]) is None
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_candidate_profile_survives_synthetic_candidate_regeneration(api_context):
    _, repository, identities = api_context
    candidate_id = _identity_parts(identities["candidate"])[2]
    profile = {
        "id": candidate_id,
        "city": "Rabat",
        "role": "Data Engineer",
        "skills": ["Python", "SQL"],
        "source": "consented_user",
    }

    repository.save_candidate(profile)
    from scraping.generate_candidates import generate_candidates

    generate_candidates(count=2, output_path=repository.settings.candidates_path)

    reloaded_repository = JsonRepository(repository.settings)
    assert reloaded_repository.get_candidate(candidate_id) == profile
    assert len(json.loads(repository.settings.candidates_path.read_text(encoding="utf-8"))) == 2


def test_legacy_candidate_profiles_are_moved_out_of_synthetic_file(tmp_path):
    synthetic_path = tmp_path / "synthetic-candidates.json"
    profiles_path = tmp_path / "candidate-profiles.json"
    legacy_profile = {
        "id": "registered-candidate",
        "source": "consented_user",
        "city": "Rabat",
    }
    synthetic_profile = {
        "id": "candidate-0001",
        "source": "synthetic",
        "city": "Fès",
    }
    synthetic_path.write_text(
        json.dumps([synthetic_profile, legacy_profile]),
        encoding="utf-8",
    )
    settings = Settings(
        project_root=tmp_path,
        jwt_secret_key="test-signing-key-that-is-at-least-32-characters",
        offers_path=tmp_path / "offers.json",
        candidates_path=synthetic_path,
        candidate_profiles_path=profiles_path,
    )

    repository = JsonRepository(settings)

    assert repository.get_candidate("registered-candidate") == legacy_profile
    assert json.loads(synthetic_path.read_text(encoding="utf-8")) == [synthetic_profile]
    assert json.loads(profiles_path.read_text(encoding="utf-8")) == [legacy_profile]


def test_registration_supports_three_roles_and_protects_admin_with_invite(api_context):
    client, _, _ = api_context
    recruiter = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new-recruiter@example.test",
            "password": "Recruiter-Password-2026!",
            "consent": True,
            "role": "recruiter",
        },
    )
    assert recruiter.status_code == 201
    assert recruiter.json()["role"] == "recruiter"

    denied = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new-admin@example.test",
            "password": "Administrator-Password-2026!",
            "consent": True,
            "role": "admin",
            "admin_invite_code": "wrong-code",
        },
    )
    assert denied.status_code == 403
    admin = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new-admin@example.test",
            "password": "Administrator-Password-2026!",
            "consent": True,
            "role": "admin",
            "admin_invite_code": "Test-admin-invitation-2026",
        },
    )
    assert admin.status_code == 201
    assert admin.json()["role"] == "admin"


def test_candidate_can_extract_profile_from_docx_without_saving_cv(api_context):
    client, repository, identities = api_context
    candidate_email, candidate_password, candidate_id = _identity_parts(identities["candidate"])
    token = _login(client, candidate_email, candidate_password)
    document_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body>
        <w:p><w:r><w:t>Data Engineer - Rabat</w:t></w:r></w:p>
        <w:p><w:r><w:t>5 ans d'expérience en Python, SQL et Docker</w:t></w:r></w:p>
        <w:p><w:r><w:t>Bac+5. Langues : Français, Anglais</w:t></w:r></w:p>
        <w:p><w:r><w:t>Résumé professionnel</w:t></w:r></w:p>
        <w:p><w:r><w:t>Ingénieure data spécialisée dans les pipelines.</w:t></w:r></w:p>
      </w:body>
    </w:document>"""
    cv_buffer = io.BytesIO()
    with zipfile.ZipFile(cv_buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", document_xml)

    response = client.post(
        "/api/v1/candidates/me/extract-cv",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "cv_filename": "mon-cv.docx",
            "cv_base64": base64.b64encode(cv_buffer.getvalue()).decode(),
        },
    )

    assert response.status_code == 200
    assert response.json()["city"] == "Rabat"
    assert response.json()["region"] == "Rabat-Salé-Kénitra"
    assert response.json()["role"] == "Data Engineer"
    assert response.json()["experience_years"] == 5
    assert response.json()["education_level"] == "Bac+5"
    assert response.json()["languages"] == ["Français", "Anglais"]
    assert {"Python", "SQL", "Docker"}.issubset(response.json()["skills"])
    assert response.json()["summary"] == "Ingénieure data spécialisée dans les pipelines."
    assert repository.get_candidate(candidate_id) is None


def test_candidate_can_extract_profile_from_text_pdf(api_context):
    client, _, identities = api_context
    candidate_email, candidate_password, _ = _identity_parts(identities["candidate"])
    token = _login(client, candidate_email, candidate_password)
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
    })
    content = DecodedStreamObject()
    content.set_data(
        b"BT /F1 12 Tf 14 TL 72 720 Td (Data Engineer Rabat Python SQL) Tj "
        b"T* (Profile) Tj "
        b"T* (Experienced data engineer building data pipelines.) Tj ET"
    )
    page[NameObject("/Contents")] = writer._add_object(content)
    pdf_buffer = io.BytesIO()
    writer.write(pdf_buffer)

    response = client.post(
        "/api/v1/candidates/me/extract-cv",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "cv_filename": "mon-cv.pdf",
            "cv_base64": base64.b64encode(pdf_buffer.getvalue()).decode(),
        },
    )

    assert response.status_code == 200
    assert response.json()["role"] == "Data Engineer"
    assert response.json()["city"] == "Rabat"
    assert {"Python", "SQL"}.issubset(response.json()["skills"])
    assert response.json()["summary"] == "Experienced data engineer building data pipelines."


def test_candidate_cv_extraction_rejects_unsupported_and_invalid_files(api_context):
    client, _, identities = api_context
    candidate_email, candidate_password, _ = _identity_parts(identities["candidate"])
    token = _login(client, candidate_email, candidate_password)
    headers = {"Authorization": f"Bearer {token}"}

    unsupported = client.post(
        "/api/v1/candidates/me/extract-cv",
        headers=headers,
        json={"cv_filename": "mon-cv.txt", "cv_base64": base64.b64encode(b"Python and profile information").decode()},
    )
    invalid_pdf = client.post(
        "/api/v1/candidates/me/extract-cv",
        headers=headers,
        json={"cv_filename": "mon-cv.pdf", "cv_base64": base64.b64encode(b"not a valid pdf document").decode()},
    )

    assert unsupported.status_code == 400
    assert invalid_pdf.status_code == 400


def test_cv_city_extraction_does_not_mistake_region_for_city():
    profile = extract_candidate_profile("Data Engineer · Python · Rabat-Salé-Kénitra")

    assert "city" not in profile
    assert "region" not in profile


def test_cv_extraction_uses_intro_paragraph_when_summary_has_no_heading():
    profile = extract_candidate_profile(
        "Data Engineer\nPython, SQL\n"
        "Experienced data engineer with five years of experience building "
        "reliable pipelines for growing teams.\nExperience\n"
    )

    assert profile["summary"] == (
        "Experienced data engineer with five years of experience building "
        "reliable pipelines for growing teams."
    )


def test_recruiter_owned_offers_accept_private_cv_applications(api_context):
    client, repository, identities = api_context
    recruiter_email, recruiter_password, _ = _identity_parts(identities["recruiter"])
    candidate_email, candidate_password, candidate_id = _identity_parts(identities["candidate"])
    recruiter_token = _login(client, recruiter_email, recruiter_password)
    candidate_token = _login(client, candidate_email, candidate_password)
    recruiter_headers = {"Authorization": f"Bearer {recruiter_token}"}
    candidate_headers = {"Authorization": f"Bearer {candidate_token}"}

    created_offer = client.post(
        "/api/v1/recruiter/offers",
        headers=recruiter_headers,
        json={
            "title": "Développeur Python",
            "company": "Entreprise recruteur",
            "city": "Rabat",
            "region": "Rabat-Salé-Kénitra",
            "description": "Concevoir des services Python et des API de production.",
            "skills": ["Python", "FastAPI"],
            "required_skills": ["Python"],
        },
    )
    assert created_offer.status_code == 201
    offer_id = created_offer.json()["id"]
    assert created_offer.json()["source"] == "platform"

    public_offers = client.get("/api/v1/offers", headers=candidate_headers)
    internal_offer = next(item for item in public_offers.json()["items"] if item["id"] == offer_id)
    assert internal_offer["can_apply"] is True
    assert "owner_id" not in internal_offer
    external_offer = next(item for item in public_offers.json()["items"] if item["id"] == "offer-1")
    assert external_offer["application_mode"] == "external"
    assert external_offer["can_apply"] is False

    cv = b"%PDF-1.4\nCandidate CV\n"
    cv_payload = {"cv_filename": "mon-cv.pdf", "cv_base64": base64.b64encode(cv).decode()}
    applied = client.post(
        f"/api/v1/offers/{offer_id}/apply",
        headers=candidate_headers,
        json=cv_payload,
    )
    assert applied.status_code == 201
    application_id = applied.json()["id"]
    assert "cv_base64" not in applied.json()

    duplicate = client.post(
        f"/api/v1/offers/{offer_id}/apply",
        headers=candidate_headers,
        json=cv_payload,
    )
    assert duplicate.status_code == 409
    external_application = client.post(
        "/api/v1/offers/offer-1/apply",
        headers=candidate_headers,
        json=cv_payload,
    )
    assert external_application.status_code == 409

    recruiter_applications = client.get(
        "/api/v1/recruiter/applications",
        headers=recruiter_headers,
    )
    assert recruiter_applications.status_code == 200
    assert recruiter_applications.json()["total"] == 1
    application = recruiter_applications.json()["items"][0]
    assert application["candidate_id"] == candidate_id
    assert application["candidate_email"] == candidate_email
    assert "cv_base64" not in application

    downloaded = client.get(
        f"/api/v1/recruiter/applications/{application_id}/cv",
        headers=recruiter_headers,
    )
    assert downloaded.status_code == 200
    assert downloaded.content == cv
    assert downloaded.headers["content-type"] == "application/pdf"

    other_recruiter = repository.create_user(
        "other-recruiter@example.test",
        "Other-Recruiter-Password-2026!",
        "recruiter",
        consent=True,
    )
    other_token = _login(client, other_recruiter["email"], "Other-Recruiter-Password-2026!")
    other_headers = {"Authorization": f"Bearer {other_token}"}
    assert client.get("/api/v1/recruiter/applications", headers=other_headers).json()["total"] == 0
    assert client.get(
        f"/api/v1/recruiter/applications/{application_id}/cv",
        headers=other_headers,
    ).status_code == 404
    assert client.get(
        "/api/v1/candidates/me/applications",
        headers=candidate_headers,
    ).json()["total"] == 1


def test_role_access_and_candidate_search_minimizes_personal_data(api_context):
    client, repository, identities = api_context
    recruiter_email, recruiter_password, _ = _identity_parts(identities["recruiter"])
    admin_email, admin_password, _ = _identity_parts(identities["admin"])
    recruiter_token = _login(client, recruiter_email, recruiter_password)
    admin_token = _login(client, admin_email, admin_password)

    repository.save_candidate({
        "id": "candidate-demo",
        "name": "Synthetic Person",
        "email": "private@example.test",
        "phone": "0600000000",
        "city": "Rabat",
        "region": "Rabat-Salé-Kénitra",
        "role": "Data Engineer",
        "skills": ["Python", "SQL"],
        "languages": ["Français"],
        "experience_years": 4,
        "education_level": "Bac+5",
        "status": "active",
    })
    repository.create_application({
        "id": "application-demo",
        "offer_id": "offer-1",
        "recruiter_id": _identity_parts(identities["recruiter"])[2],
        "candidate_id": "candidate-demo",
        "candidate_email": "private@example.test",
        "cv_filename": "candidate.pdf",
        "cv_base64": base64.b64encode(b"%PDF-1.4\n").decode(),
        "status": "received",
    })
    search = client.get(
        "/api/v1/candidates/search",
        headers={"Authorization": f"Bearer {recruiter_token}"},
        params={"skill": "Python"},
    )
    assert search.status_code == 200
    public_candidate = search.json()["items"][0]
    assert "email" not in public_candidate
    assert "phone" not in public_candidate
    assert "name" not in public_candidate

    forbidden = client.get(
        "/api/v1/analytics/summary",
        headers={"Authorization": f"Bearer {recruiter_token}"},
    )
    assert forbidden.status_code == 403
    allowed = client.get(
        "/api/v1/analytics/summary",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert allowed.status_code == 200


def test_dashboard_uses_live_offers_instead_of_stale_training_summary(api_context):
    client, repository, identities = api_context
    admin_email, admin_password, _ = _identity_parts(identities["admin"])
    admin_token = _login(client, admin_email, admin_password)
    repository.settings.training_report_path.write_text(
        json.dumps({
            "market_summary": {
                "offers_count": 7,
                "top_skills": [],
                "by_sector": {},
                "by_region": {},
                "salary_mad": {"count": 0, "mean": None, "median": None},
            }
        }),
        encoding="utf-8",
    )

    response = client.get(
        "/api/v1/analytics/summary",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 200
    assert response.json()["market"]["offers_count"] == 1


def test_admin_user_controls_audit_and_skill_alias_merge(api_context):
    client, _, identities = api_context
    admin_email, admin_password, admin_id = _identity_parts(identities["admin"])
    recruiter_email, recruiter_password, recruiter_id = _identity_parts(identities["recruiter"])
    admin_token = _login(client, admin_email, admin_password)
    recruiter_token = _login(client, recruiter_email, recruiter_password)

    denied = client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {recruiter_token}"},
    )
    assert denied.status_code == 403
    created_skill = client.post(
        "/api/v1/admin/skills",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"name": "Vector Database", "aliases": ["Vector DB"], "category": "database"},
    )
    assert created_skill.status_code == 201
    updated_skill = client.patch(
        "/api/v1/admin/skills/Vector%20Database",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"aliases_to_add": ["Vector store"]},
    )
    assert updated_skill.status_code == 200
    assert "vector store" in updated_skill.json()["aliases"]

    suspended = client.patch(
        f"/api/v1/admin/users/{recruiter_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"active": False},
    )
    assert suspended.status_code == 200
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {recruiter_token}"},
    ).status_code == 401
    self_demotion = client.patch(
        f"/api/v1/admin/users/{admin_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"role": "candidate"},
    )
    assert self_demotion.status_code == 409
    audit = client.get(
        "/api/v1/admin/audit",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert audit.status_code == 200
    assert any(event["action"] == "user.updated" for event in audit.json()["items"])


def test_admin_can_create_non_public_role_only_with_consent(api_context):
    client, _, identities = api_context
    admin_email, admin_password, _ = _identity_parts(identities["admin"])
    admin_token = _login(client, admin_email, admin_password)
    headers = {"Authorization": f"Bearer {admin_token}"}

    denied = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "new-recruiter@example.test",
            "password": "Recruiter-Password-2026!",
            "role": "recruiter",
            "consent": False,
        },
    )
    assert denied.status_code == 400
    created = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "new-recruiter@example.test",
            "password": "Recruiter-Password-2026!",
            "role": "recruiter",
            "consent": True,
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "recruiter"
    assert "password_hash" not in created.json()


def test_offer_refresh_status_requires_authentication_and_reports_catalog_size(api_context):
    client, _, identities = api_context
    recruiter_email, recruiter_password, _ = _identity_parts(identities["recruiter"])

    assert client.get("/api/v1/offers/refresh").status_code == 401

    token = _login(client, recruiter_email, recruiter_password)
    response = client.get(
        "/api/v1/offers/refresh",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "idle"
    assert response.json()["total_offers"] == 1


def test_authentication_and_pagination(api_context):
    client, _, identities = api_context
    recruiter_email, recruiter_password, _ = _identity_parts(identities["recruiter"])
    assert client.get("/api/v1/offers").status_code == 401
    token = _login(client, recruiter_email, recruiter_password)
    response = client.get(
        "/api/v1/offers",
        headers={"Authorization": f"Bearer {token}"},
        params={"offset": 0, "limit": 1},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert len(response.json()["items"]) == 1
    assert client.get(
        "/api/v1/offers",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    ).status_code == 401
