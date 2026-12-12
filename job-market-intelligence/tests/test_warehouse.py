import json

import pytest

import warehouse.mongo_postgres_etl as warehouse
from warehouse.mongo_postgres_etl import WarehouseETL


def test_postgres_rows_use_real_offer_values_and_deduplicate_dimensions(tmp_path):
    source = tmp_path / "offers.json"
    source.write_text(json.dumps([
        {
            "id": "offer-1",
            "title": "Data Engineer",
            "source": "dreamjob",
            "url": "https://example.test/offer-1",
            "publication_date": "2026-03-05",
            "city": "Rabat",
            "region": "Rabat-Salé-Kénitra",
            "sector": "Tech",
            "company": "Example",
            "skills": ["SQL", "Python"],
            "required_skills": ["SQL"],
            "optional_skills": ["Python"],
        },
        {
            "id": "offer-2",
            "title": "Analyste",
            "source": "emploisco",
            "publication_date": "",
            "city": "",
            "region": "",
            "sector": "",
            "company": "",
            "skills": ["sql"],
            "required_skills": ["sql"],
            "optional_skills": [],
        },
    ]), encoding="utf-8")

    rows = WarehouseETL(source).to_postgres_rows()

    assert len(rows["dim_temps"]) == 1
    assert rows["fait_offres"][0]["id_temps"] == 1
    assert rows["fait_offres"][1]["id_temps"] is None
    assert len(rows["dim_competence"]) == 2
    assert len(rows["dim_lieu"]) == 2
    assert rows["dim_lieu"][1] == {"ville": "Non précisée", "region": "Non précisée"}
    assert rows["offre_competence"] == [
        {"id_offre": "offer-1", "id_competence": 1, "est_obligatoire": True, "est_optionnelle": False},
        {"id_offre": "offer-1", "id_competence": 2, "est_obligatoire": False, "est_optionnelle": True},
        {"id_offre": "offer-2", "id_competence": 1, "est_obligatoire": True, "est_optionnelle": False},
    ]


def test_invalid_publication_date_is_reported(tmp_path):
    source = tmp_path / "offers.json"
    source.write_text(json.dumps([{"id": "offer-1", "publication_date": "not-a-date"}]), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid publication_date"):
        WarehouseETL(source).to_postgres_rows()


def test_warehouse_refuses_to_load_empty_catalog(tmp_path, monkeypatch):
    source = tmp_path / "offers.json"
    source.write_text("[]", encoding="utf-8")
    monkeypatch.setenv("POSTGRES_USER", "jobmarket")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")
    monkeypatch.setattr(
        warehouse.psycopg,
        "connect",
        lambda: pytest.fail("Must not connect for an empty catalogue"),
    )

    with pytest.raises(ValueError, match="empty offers dataset"):
        WarehouseETL(source).load_to_postgres()


def test_missing_source_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="Cleaned offers file not found"):
        WarehouseETL(tmp_path / "missing.json").load_offers()
