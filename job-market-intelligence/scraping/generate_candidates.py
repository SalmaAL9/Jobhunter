from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from faker import Faker


REGIONS = {
    "Casablanca": "Casablanca-Settat",
    "Rabat": "Rabat-Salé-Kénitra",
    "Marrakech": "Marrakech-Safi",
    "Fès": "Fès-Meknès",
    "Tanger": "Tanger-Tétouan-Al Hoceima",
    "Agadir": "Souss-Massa",
    "Kenitra": "Rabat-Salé-Kénitra",
    "Oujda": "Oriental",
    "Essaouira": "Marrakech-Safi",
    "Meknès": "Fès-Meknès",
}

SKILL_LIBRARY = [
    "Python", "SQL", "PostgreSQL", "MongoDB", "Pandas", "Spark", "Power BI",
    "Tableau", "Docker", "Kubernetes", "Machine Learning", "NLP", "FastAPI",
    "Scikit-learn", "Airflow", "Java", "JavaScript", "TypeScript", "React",
    "Node.js", "Git", "Linux", "ETL", "Data Modeling", "Excel", "AWS", "Azure",
    "GCP", "Kafka", "Flask", "Django", "C++", "Go", "C#", "Snowflake"
]

EDUCATIONS = ["Bac+2", "Bac+3", "Bac+5", "Ingénieur", "Master", "Doctorat"]
ROLES = [
    "Data Analyst", "Data Scientist", "Data Engineer", "Python Developer",
    "Machine Learning Engineer", "Business Intelligence Analyst", "DevOps Engineer",
    "Product Analyst", "Full Stack Developer", "Cybersecurity Analyst"
]
LANGUAGES = ["Français", "Anglais", "Arabe", "Espagnol"]


def generate_candidate_profile(fake: Faker, index: int) -> dict[str, Any]:
    city = fake.random_element(elements=list(REGIONS.keys()))
    role = fake.random_element(elements=ROLES)
    skills = fake.random_elements(elements=SKILL_LIBRARY, length=fake.random_int(min=4, max=10), unique=True)
    languages = fake.random_elements(elements=LANGUAGES, length=fake.random_int(min=1, max=3), unique=True)
    profile = {
        "id": f"candidate-{index:04d}",
        "name": fake.name(),
        "city": city,
        "region": REGIONS[city],
        "role": role,
        "experience_years": fake.random_int(min=0, max=8),
        "education_level": fake.random_element(elements=EDUCATIONS),
        "languages": languages,
        "skills": skills,
        "status": "active",
        "source": "synthetic",
        "email": fake.safe_email(),
        "phone": fake.phone_number()[:10],
    }
    return profile


def generate_candidates(count: int = 1000, output_path: str | Path = "data_lake/candidates/synthetic_candidates.json") -> list[dict[str, Any]]:
    fake = Faker("fr_FR")
    fake.seed_instance(42)
    profiles = [generate_candidate_profile(fake, i) for i in range(1, count + 1)]
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
    return profiles


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic candidate profiles for the Moroccan job market project.")
    parser.add_argument("--count", type=int, default=1000, help="Nombre de profils candidats à générer")
    parser.add_argument("--output", type=str, default="data_lake/candidates/synthetic_candidates.json")
    args = parser.parse_args()
    profiles = generate_candidates(count=args.count, output_path=args.output)
    print(f"Generated {len(profiles)} synthetic profiles to {args.output}")
