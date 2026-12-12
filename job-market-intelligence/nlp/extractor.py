from __future__ import annotations

import re

from .skills_catalog import SKILL_ALIASES

LANGUAGE_PATTERNS = {
    "Français": ["français", "francais", "fr"],
    "Anglais": ["anglais", "en"],
    "Arabe": ["arabe", "ar"],
    "Espagnol": ["espagnol", "es"],
}

EDUCATION_PATTERNS = {
    "Bac+2": ["bac+2", "bts", "dut"],
    "Bac+3": ["bac+3", "licence", "license"],
    "Bac+5": ["bac+5", "master", "mastère", "ingenieur", "ingénieur"],
    "Ingénieur": ["ingénieur", "ingenieur"],
    "Doctorat": ["doctorat", "phd"],
}


def extract_skills(text: str | None, skill_pool: list[str] | None = None) -> list[str]:
    if not text:
        return []
    haystack = text.lower()
    skills = skill_pool or list(SKILL_ALIASES)
    detected: list[str] = []
    seen: set[str] = set()
    for skill in skills:
        if skill.lower() in haystack:
            if skill not in seen:
                detected.append(skill)
                seen.add(skill)
            continue
        for alias in SKILL_ALIASES.get(skill, []):
            if alias.lower() in haystack:
                if skill not in seen:
                    detected.append(skill)
                    seen.add(skill)
                break
    return detected


def extract_languages(text: str | None) -> list[str]:
    if not text:
        return []
    lowered = text.lower()
    found: list[str] = []
    for language, patterns in LANGUAGE_PATTERNS.items():
        if any(pattern in lowered for pattern in patterns):
            found.append(language)
    return found


def extract_experience_years(text: str | None) -> int | None:
    if not text:
        return None
    match = re.search(r"(\d+)\s*(?:à|-)\s*(\d+)\s*ans?|\+?\s*(\d+)\s*ans?", text, flags=re.I)
    if not match:
        return None
    if match.group(1) and match.group(2):
        return int(match.group(1))
    if match.group(3):
        return int(match.group(3))
    return None


def extract_education_level(text: str | None) -> str | None:
    if not text:
        return None
    lowered = text.lower()
    for level, patterns in EDUCATION_PATTERNS.items():
        if any(pattern in lowered for pattern in patterns):
            return level
    return None


def split_required_optional_skills(text: str | None, extracted_skills: list[str]) -> tuple[list[str], list[str]]:
    if not text:
        return extracted_skills, []
    lowered = text.lower()
    required_markers = ["obligatoire", "minimum", "must have", "exigé", "exigée", "expérience requise"]
    optional_markers = ["souhaité", "optional", "optionnel", "nice to have", "à l'aire", "préférable"]
    required = [s for s in extracted_skills if any(marker in lowered for marker in required_markers) and s.lower() in lowered]
    optional = [s for s in extracted_skills if any(marker in lowered for marker in optional_markers) and s.lower() in lowered]
    if not required and not optional:
        return extracted_skills[: max(1, len(extracted_skills) // 2)], extracted_skills[max(1, len(extracted_skills) // 2):]
    return required or extracted_skills, optional or []


def parse_salary_to_mad(salary_text: str | None) -> tuple[int | None, int | None]:
    if not salary_text:
        return None, None
    nums = re.findall(r"(\d{3,6})", salary_text.replace(" ", ""))
    if not nums:
        return None, None
    numbers = [int(x) for x in nums[:2]]
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    return numbers[0], numbers[1]
