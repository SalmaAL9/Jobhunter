from etl.normalization import (
    dedupe_key,
    is_duplicate,
    normalize_city,
    normalize_contract,
    normalize_education,
    normalize_offer,
    normalize_region,
)


def test_normalize_city_handles_moroccan_variants():
    assert normalize_city("Dar El Beida") == "Casablanca"
    assert normalize_city("Casa") == "Casablanca"


def test_normalize_contract_and_education():
    assert normalize_contract("CDD") == "CDD"
    assert normalize_contract("Temps plein / CDI") == "CDI"
    assert normalize_education("Master") == "Bac+5"


def test_normalize_region_maps_moroccan_cities_to_their_regions():
    assert normalize_region("Kénitra") == "Rabat-Salé-Kénitra"
    assert normalize_region("Agadir") == "Souss-Massa"
    assert normalize_region("Oujda") == "Oriental"
    assert normalize_region("Dakhla") == "Dakhla-Oued Ed-Dahab"


def test_normalize_offer_extracts_skills_and_regions():
    offer = {
        "id": "phase2-demo",
        "source": "rekrute",
        "title": "Développeur Python",
        "company": "Maroc Digital",
        "city": "Casablanca",
        "sector": "Digital",
        "contract_type": "CDI",
        "description": "Nous recherchons un développeur Python avec SQL, Docker et FastAPI. Expérience 3 ans. Anglais et français.",
        "skills": ["Python", "SQL"],
        "languages": ["Français", "Anglais"],
        "url": "https://example.com/phase2-demo",
    }
    normalized = normalize_offer(offer)
    assert normalized["title"] == "Python Developer"
    assert "Python" in normalized["skills"]
    assert "SQL" in normalized["skills"]
    assert normalized["region"] == "Casablanca-Settat"
    assert normalized["experience_years"] == 3


def test_normalization_does_not_invent_missing_offer_fields():
    normalized = normalize_offer({
        "id": "unverified-offer",
        "source": "unknown",
        "title": "Poste",
        "url": "https://example.test/offer",
    })

    assert normalized["data_quality"] == "unverified"
    assert normalized["city"] == "Non précisée"
    assert normalized["sector"] == "Non précisé"
    assert normalized["contract_type"] == "Non précisé"
    assert normalized["education_level"] == "Non précisé"
    assert normalized["salary_min_mad"] is None
    assert normalized["publication_date"] == ""
    assert normalized["application_deadline"] == ""


def test_fuzzy_deduplication_does_not_drop_distinct_offers_from_same_source():
    first = normalize_offer({
        "id": "public-1",
        "source": "emploi_public",
        "title": "Infirmier de premier grade",
        "company": "Ministère de la Santé",
        "city": "Maroc",
        "url": "https://www.emploi-public.ma/fr/concours/details/1",
    })
    second = normalize_offer({
        "id": "public-2",
        "source": "emploi_public",
        "title": "Infirmier de premier grade",
        "company": "Ministère de la Santé",
        "city": "Maroc",
        "url": "https://www.emploi-public.ma/fr/concours/details/2",
    })

    assert dedupe_key(first) != dedupe_key(second)
    assert not is_duplicate(second, {dedupe_key(first): first})
