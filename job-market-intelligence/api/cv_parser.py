from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from nlp.skills_catalog import SKILL_ALIASES

MAX_CV_BYTES = 5 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024

CITY_REGION_BY_CITY = {
    "Agadir": "Souss-Massa",
    "Al Hoceima": "Tanger-Tétouan-Al Hoceima",
    "Aousserd": "Dakhla-Oued Ed-Dahab",
    "Azilal": "Béni Mellal-Khénifra",
    "Béni Mellal": "Béni Mellal-Khénifra",
    "Benslimane": "Casablanca-Settat",
    "Berkane": "Oriental",
    "Berrechid": "Casablanca-Settat",
    "Boujdour": "Laâyoune-Sakia El Hamra",
    "Boulemane": "Fès-Meknès",
    "Casablanca": "Casablanca-Settat",
    "Chefchaouen": "Tanger-Tétouan-Al Hoceima",
    "Chichaoua": "Marrakech-Safi",
    "Dakhla": "Dakhla-Oued Ed-Dahab",
    "El Jadida": "Casablanca-Settat",
    "El Kelaâ des Sraghna": "Marrakech-Safi",
    "Es-Semara": "Laâyoune-Sakia El Hamra",
    "Errachidia": "Drâa-Tafilalet",
    "Essaouira": "Marrakech-Safi",
    "Fès": "Fès-Meknès",
    "Fquih Ben Salah": "Béni Mellal-Khénifra",
    "Figuig": "Oriental",
    "Guelmim": "Guelmim-Oued Noun",
    "Guercif": "Oriental",
    "Ifrane": "Fès-Meknès",
    "Inezgane": "Souss-Massa",
    "Jerada": "Oriental",
    "Kénitra": "Rabat-Salé-Kénitra",
    "Khémisset": "Rabat-Salé-Kénitra",
    "Khénifra": "Béni Mellal-Khénifra",
    "Khouribga": "Béni Mellal-Khénifra",
    "Laâyoune": "Laâyoune-Sakia El Hamra",
    "Larache": "Tanger-Tétouan-Al Hoceima",
    "Marrakech": "Marrakech-Safi",
    "Meknès": "Fès-Meknès",
    "Midelt": "Drâa-Tafilalet",
    "Mohammedia": "Casablanca-Settat",
    "Nador": "Oriental",
    "Oujda": "Oriental",
    "Ouarzazate": "Drâa-Tafilalet",
    "Ouezzane": "Tanger-Tétouan-Al Hoceima",
    "Rabat": "Rabat-Salé-Kénitra",
    "Safi": "Marrakech-Safi",
    "Salé": "Rabat-Salé-Kénitra",
    "Sefrou": "Fès-Meknès",
    "Settat": "Casablanca-Settat",
    "Sidi Ifni": "Guelmim-Oued Noun",
    "Sidi Kacem": "Rabat-Salé-Kénitra",
    "Sidi Slimane": "Rabat-Salé-Kénitra",
    "Skhirat": "Rabat-Salé-Kénitra",
    "Tan-Tan": "Guelmim-Oued Noun",
    "Tanger": "Tanger-Tétouan-Al Hoceima",
    "Taroudant": "Souss-Massa",
    "Taza": "Fès-Meknès",
    "Tétouan": "Tanger-Tétouan-Al Hoceima",
    "Tinghir": "Drâa-Tafilalet",
    "Tiznit": "Souss-Massa",
    "Youssoufia": "Marrakech-Safi",
    "Zagora": "Drâa-Tafilalet",
}

ROLE_TITLES = (
    "Data Engineer",
    "Data Analyst",
    "Data Scientist",
    "Data Architect",
    "Business Analyst",
    "Machine Learning Engineer",
    "Développeur Full Stack",
    "Développeur",
    "Software Engineer",
    "Ingénieur logiciel",
    "Ingénieur DevOps",
    "DevOps Engineer",
    "Chef de projet",
    "Product Manager",
    "Consultant Data",
    "Analyste BI",
)


def _extract_docx_text(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if sum(member.file_size for member in members) > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ValueError("Le CV DOCX est trop volumineux une fois décompressé.")
            if "[Content_Types].xml" not in archive.namelist():
                raise ValueError("Le fichier DOCX est invalide.")
            document_xml = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("Le fichier DOCX est invalide.") from exc

    try:
        document = ElementTree.fromstring(document_xml)
    except ElementTree.ParseError as exc:
        raise ValueError("Le contenu du fichier DOCX est invalide.") from exc

    paragraphs = []
    for paragraph in document.iter():
        if paragraph.tag.endswith("}p"):
            text = "".join(
                node.text or ""
                for node in paragraph.iter()
                if node.tag.endswith("}t")
            ).strip()
            if text:
                paragraphs.append(text)
    return "\n".join(paragraphs)


def extract_cv_text(filename: str, content: bytes) -> str:
    if not content or len(content) > MAX_CV_BYTES:
        raise ValueError("Le CV doit faire 5 Mo maximum.")

    extension = Path(filename.replace("\\", "/")).suffix.casefold()
    if extension == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise ValueError("Le contenu du fichier ne correspond pas à un PDF.")
        try:
            reader = PdfReader(io.BytesIO(content), strict=False)
            if reader.is_encrypted:
                raise ValueError("Les PDF protégés par mot de passe ne peuvent pas être analysés.")
            if len(reader.pages) > 30:
                raise ValueError("Le CV ne peut pas contenir plus de 30 pages.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except ValueError:
            raise
        except PdfReadError as exc:
            raise ValueError("Le fichier PDF est invalide ou illisible.") from exc
    elif extension == ".docx":
        text = _extract_docx_text(content)
    else:
        raise ValueError("Choisissez un CV au format PDF ou DOCX.")

    text = text.replace("\xa0", " ")
    if not text.strip():
        raise ValueError(
            "Aucun texte lisible n’a été trouvé. Pour un CV scanné, remplissez le profil manuellement."
        )
    return text


def _find_city(text: str) -> tuple[str, str] | None:
    city_text = text
    for region in sorted(set(CITY_REGION_BY_CITY.values()), key=len, reverse=True):
        city_text = re.sub(re.escape(region), " ", city_text, flags=re.IGNORECASE)
    matches = []
    for city, region in CITY_REGION_BY_CITY.items():
        match = re.search(rf"(?<!\w){re.escape(city)}(?!\w)", city_text, re.IGNORECASE)
        if match:
            matches.append((match.start(), city, region))
    if not matches:
        return None
    _, city, region = min(matches)
    return city, region


def _find_role(text: str) -> str | None:
    first_page = text[:3000]
    for title in ROLE_TITLES:
        if re.search(rf"(?<!\w){re.escape(title)}(?!\w)", first_page, re.IGNORECASE):
            return title
    return None


def _find_experience(text: str) -> int | None:
    matches = re.findall(
        r"(?<!\d)(\d{1,2})\s*\+?\s*(?:ans?|années?)\s*(?:d['’ ]?expérience|of experience)",
        text,
        re.IGNORECASE,
    )
    values = [int(value) for value in matches if 0 <= int(value) <= 60]
    return values[0] if values else None


def _find_education(text: str) -> str | None:
    normalized = text.casefold()
    if re.search(r"\b(?:doctorat|ph\.?d\.?)\b", normalized):
        return "Doctorat"
    if re.search(r"\b(?:bac\s*\+\s*5|master|ingénieur|engineer degree)\b", normalized):
        return "Bac+5"
    if re.search(r"\b(?:bac\s*\+\s*3|licence|bachelor)\b", normalized):
        return "Bac+3"
    if re.search(r"\b(?:bac\s*\+\s*2|bts|dut)\b", normalized):
        return "Bac+2"
    return None


def _find_languages(text: str) -> list[str]:
    languages = (
        ("Français", r"\b(?:français|francais|french)\b"),
        ("Arabe", r"\b(?:arabe|arabic)\b"),
        ("Anglais", r"\b(?:anglais|english)\b"),
        ("Espagnol", r"\b(?:espagnol|spanish)\b"),
        ("Allemand", r"\b(?:allemand|german)\b"),
    )
    return [label for label, pattern in languages if re.search(pattern, text, re.IGNORECASE)]


def _find_skills(text: str) -> list[str]:
    found = []
    for skill, aliases in SKILL_ALIASES.items():
        terms = [skill, *aliases]
        if any(
            len(term) >= 3 or term.casefold() in {"c++", "c#", "ci/cd"}
            for term in terms
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", text, re.IGNORECASE)
        ):
            found.append(skill)
    return found


def _find_summary(text: str) -> str | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    heading = re.compile(
        r"^(?P<label>profil(?: professionnel| personnel)?|résumé(?: professionnel)?|"
        r"professional (?:summary|profile)|personal profile|career summary|"
        r"profile|summary|about me|à propos(?: de moi)?|présentation|"
        r"objectif professionnel|objective)(?=$|[\s:])\s*:?\s*(?P<summary>.*)$",
        re.IGNORECASE,
    )
    section_heading = re.compile(
        r"^(?:expériences?(?: professionnelles?)?|experience|formations?|éducation|"
        r"education|compétences|skills|langues|languages|profil(?: professionnel| "
        r"personnel)?|résumé(?: professionnel)?|professional (?:summary|profile)|"
        r"personal profile|career summary|profile|summary|about me|"
        r"à propos(?: de moi)?|présentation|objectif professionnel|objective)\s*:?\s*$",
        re.IGNORECASE,
    )
    for index, line in enumerate(lines):
        match = heading.match(line)
        if not match:
            continue
        summary_text = match.group("summary").strip()
        label = match.group("label").strip()
        if (
            len(summary_text) > 1
            and summary_text[0].casefold() == label[-1].casefold()
            and summary_text[1].isspace()
        ):
            summary_text = summary_text[1:].lstrip()
        summary_lines = [summary_text] if summary_text else []
        for following in lines[index + 1:]:
            if section_heading.match(following):
                break
            summary_lines.append(following)
            if len(" ".join(summary_lines)) >= 1200:
                break
        summary = " ".join(summary_lines).strip()
        if summary:
            return summary[:5000]

    for line in lines[:20]:
        if section_heading.match(line):
            break
        if heading.match(line) or len(line) > 1200 or "@" in line or "://" in line:
            continue
        if len(re.findall(r"\b[\w'-]+\b", line)) >= 12:
            return line[:5000]
    return None


def extract_candidate_profile(text: str) -> dict[str, object]:
    profile: dict[str, object] = {}
    city = _find_city(text)
    if city:
        profile["city"], profile["region"] = city

    role = _find_role(text)
    if role:
        profile["role"] = role

    experience_years = _find_experience(text)
    if experience_years is not None:
        profile["experience_years"] = experience_years

    education_level = _find_education(text)
    if education_level:
        profile["education_level"] = education_level

    languages = _find_languages(text)
    if languages:
        profile["languages"] = languages

    skills = _find_skills(text)
    if skills:
        profile["skills"] = skills

    summary = _find_summary(text)
    if summary:
        profile["summary"] = summary

    if not profile:
        raise ValueError(
            "Aucune information de profil n’a pu être extraite. Remplissez les champs manuellement."
        )
    return profile
