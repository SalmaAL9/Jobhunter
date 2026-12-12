from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher

from nlp.extractor import (
    extract_education_level,
    extract_experience_years,
    extract_languages,
    extract_skills,
    parse_salary_to_mad,
    split_required_optional_skills,
)
from nlp.skills_catalog import SKILL_ALIASES

CITY_NORMALIZATION = {
    "Casa": "Casablanca",
    "Casablanca,": "Casablanca",
    "Dar El Beida": "Casablanca",
    "Dar El Beida ": "Casablanca",
    "Rabat ": "Rabat",
    "Kénitra": "Kénitra",
    "Kenitra": "Kénitra",
    "Marrakech ": "Marrakech",
    "Tanger ": "Tanger",
    "Fès": "Fès",
    "Fes": "Fès",
    "Settat": "Settat",
    "Jorf Lasfar": "Jorf Lasfar",
}

REGION_NORMALIZATION = {
    "Casablanca": "Casablanca-Settat",
    "Berrechid": "Casablanca-Settat",
    "Benslimane": "Casablanca-Settat",
    "El Jadida": "Casablanca-Settat",
    "Mohammedia": "Casablanca-Settat",
    "Settat": "Casablanca-Settat",
    "Rabat": "Rabat-Salé-Kénitra",
    "Salé": "Rabat-Salé-Kénitra",
    "Skhirat": "Rabat-Salé-Kénitra",
    "Khémisset": "Rabat-Salé-Kénitra",
    "Sidi Kacem": "Rabat-Salé-Kénitra",
    "Sidi Slimane": "Rabat-Salé-Kénitra",
    "Marrakech": "Marrakech-Safi",
    "Safi": "Marrakech-Safi",
    "Essaouira": "Marrakech-Safi",
    "Chichaoua": "Marrakech-Safi",
    "Youssoufia": "Marrakech-Safi",
    "El Kelaâ des Sraghna": "Marrakech-Safi",
    "Tanger": "Tanger-Tétouan-Al Hoceima",
    "Tétouan": "Tanger-Tétouan-Al Hoceima",
    "Al Hoceima": "Tanger-Tétouan-Al Hoceima",
    "Chefchaouen": "Tanger-Tétouan-Al Hoceima",
    "Larache": "Tanger-Tétouan-Al Hoceima",
    "Ouezzane": "Tanger-Tétouan-Al Hoceima",
    "Fès": "Fès-Meknès",
    "Meknès": "Fès-Meknès",
    "Ifrane": "Fès-Meknès",
    "Sefrou": "Fès-Meknès",
    "Taza": "Fès-Meknès",
    "Boulemane": "Fès-Meknès",
    "Agadir": "Souss-Massa",
    "Taroudant": "Souss-Massa",
    "Tiznit": "Souss-Massa",
    "Tata": "Souss-Massa",
    "Inezgane": "Souss-Massa",
    "Aït Melloul": "Souss-Massa",
    "Béni Mellal": "Béni Mellal-Khénifra",
    "Azilal": "Béni Mellal-Khénifra",
    "Khénifra": "Béni Mellal-Khénifra",
    "Khouribga": "Béni Mellal-Khénifra",
    "Fquih Ben Salah": "Béni Mellal-Khénifra",
    "Oujda": "Oriental",
    "Berkane": "Oriental",
    "Nador": "Oriental",
    "Taourirt": "Oriental",
    "Jerada": "Oriental",
    "Figuig": "Oriental",
    "Guercif": "Oriental",
    "Driouch": "Oriental",
    "Errachidia": "Drâa-Tafilalet",
    "Ouarzazate": "Drâa-Tafilalet",
    "Midelt": "Drâa-Tafilalet",
    "Tinghir": "Drâa-Tafilalet",
    "Zagora": "Drâa-Tafilalet",
    "Guelmim": "Guelmim-Oued Noun",
    "Tan-Tan": "Guelmim-Oued Noun",
    "Sidi Ifni": "Guelmim-Oued Noun",
    "Laâyoune": "Laâyoune-Sakia El Hamra",
    "Boujdour": "Laâyoune-Sakia El Hamra",
    "Es-Semara": "Laâyoune-Sakia El Hamra",
    "Tarfaya": "Laâyoune-Sakia El Hamra",
    "Dakhla": "Dakhla-Oued Ed-Dahab",
    "Aousserd": "Dakhla-Oued Ed-Dahab",
    "Kénitra": "Rabat-Salé-Kénitra",
    "Jorf Lasfar": "Casablanca-Settat",
}

CONTRACT_MAP = {
    "cdi": "CDI",
    "cdd": "CDD",
    "stage": "Stage",
    "intérim": "Intérim",
    "freelance": "Freelance",
}

EDUCATION_MAP = {
    "bac+2": "Bac+2",
    "bac+3": "Bac+3",
    "bac+5": "Bac+5",
    "master": "Bac+5",
    "licence": "Bac+3",
    "bts": "Bac+2",
    "dut": "Bac+2",
    "ingénieur": "Ingénieur",
    "ingenieur": "Ingénieur",
    "doctorat": "Doctorat",
}


def normalize_city(raw_city: str | None) -> str:
    city = (raw_city or "").strip()
    if not city:
        return "Non précisée"
    normalized = city.replace("\n", " ").strip()
    return CITY_NORMALIZATION.get(normalized, normalized)


def normalize_region(raw_city: str | None) -> str:
    city = normalize_city(raw_city)
    return REGION_NORMALIZATION.get(city, "Région à préciser")


def normalize_contract(raw_contract: str | None) -> str:
    text = (raw_contract or "").lower().strip()
    for key, value in CONTRACT_MAP.items():
        if key in text:
            return value
    if not text:
        return "Non précisé"
    return text.upper()


def normalize_education(raw_education: str | None) -> str:
    text = (raw_education or "").lower().strip()
    if not text:
        return "Non précisé"
    for key, value in EDUCATION_MAP.items():
        if key in text:
            return value
    return raw_education or "Non précisé"


def normalize_title(title: str | None) -> str:
    text = (title or "").strip()
    if not text:
        return "Poste non identifié"
    replacements = {
        "Développeur Python": "Python Developer",
        "Developpeur Python": "Python Developer",
        "Data scientist": "Data Scientist",
        "Data analyst": "Data Analyst",
        "Data engineer": "Data Engineer",
    }
    lowered = text.lower()
    for source, target in replacements.items():
        if source.lower() in lowered:
            return target
    return text


def normalize_salary(salary_text: str | None) -> tuple[int | None, int | None]:
    if not salary_text:
        return None, None
    text = salary_text.lower()
    if "mad" not in text and "dh" not in text and "dirham" not in text:
        return parse_salary_to_mad(salary_text)
    if "-" in text or "à" in text:
        values = re.findall(r"(\d{3,6})", text)
        if len(values) >= 2:
            return int(values[0]), int(values[1])
    return parse_salary_to_mad(salary_text)


def dedupe_key(offer: dict) -> str:
    if offer.get("source") == "emploi_public" and offer.get("url"):
        return hashlib.sha256(
            f"emploi_public|{offer['url']}".lower().encode("utf-8")
        ).hexdigest()[:16]
    text = "|".join([
        str(offer.get("title") or ""),
        str(offer.get("company") or ""),
        str(offer.get("city") or ""),
        str(offer.get("source") or ""),
    ]).lower()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def is_duplicate(candidate: dict, seen: dict[str, dict]) -> bool:
    key = dedupe_key(candidate)
    if key in seen:
        return True
    for existing in seen.values():
        if candidate.get("source") == existing.get("source"):
            continue
        similarity = SequenceMatcher(
            None,
            (candidate.get("title") or "").lower(),
            (existing.get("title") or "").lower(),
        ).ratio()
        if similarity > 0.82 and (candidate.get("company") or "") == (existing.get("company") or ""):
            return True
    return False


def normalize_offer(raw_offer: dict) -> dict:
    description = str(raw_offer.get("description") or "")
    title = normalize_title(raw_offer.get("title"))
    city = normalize_city(raw_offer.get("city"))
    region = normalize_region(city)
    salary_min, salary_max = normalize_salary(raw_offer.get("salary"))
    experience_years = extract_experience_years(description) or extract_experience_years(str(raw_offer.get("experience_required") or ""))
    education_level = normalize_education(raw_offer.get("education_level") or extract_education_level(description))
    languages = extract_languages(description + " " + " ".join(raw_offer.get("languages") or []))
    detected_skills = extract_skills(description + " " + " ".join(raw_offer.get("skills") or []) + " " + title, list(SKILL_ALIASES))
    required_skills, optional_skills = split_required_optional_skills(description, detected_skills)

    return {
        "id": raw_offer.get("id") or dedupe_key(raw_offer),
        "title": title,
        "company": str(raw_offer.get("company") or "Entreprise non identifiée"),
        "city": city,
        "region": region,
        "sector": str(raw_offer.get("sector") or "Non précisé"),
        "contract_type": normalize_contract(raw_offer.get("contract_type")),
        "salary_min_mad": salary_min,
        "salary_max_mad": salary_max,
        "experience_required": str(raw_offer.get("experience_required") or (f"{experience_years} ans" if experience_years else "Non spécifiée")),
        "experience_years": experience_years,
        "education_level": education_level,
        "languages": languages,
        "skills": detected_skills,
        "required_skills": required_skills,
        "optional_skills": optional_skills,
        "description": description,
        "publication_date": raw_offer.get("publication_date") or "",
        "application_deadline": str(raw_offer.get("application_deadline") or ""),
        "source": raw_offer.get("source") or "unknown",
        "data_quality": raw_offer.get("data_quality") or "unverified",
        "url": raw_offer.get("url") or "",
    }
