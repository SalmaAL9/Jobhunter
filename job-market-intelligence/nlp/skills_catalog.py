from __future__ import annotations

SKILL_ALIASES = {
    "Python": ["python", "py"],
    "SQL": ["sql", "postgresql", "mysql", "oracle sql"],
    "PostgreSQL": ["postgres", "postgresql"],
    "MongoDB": ["mongodb", "mongo"],
    "Pandas": ["pandas", "pandas dataframe"],
    "Spark": ["spark", "pyspark"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"],
    "Docker": ["docker", "containers"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Machine Learning": ["machine learning", "ml"],
    "NLP": ["natural language processing", "nlp"],
    "FastAPI": ["fastapi", "fast api"],
    "Scikit-learn": ["scikit-learn", "sklearn"],
    "Airflow": ["airflow"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js"],
    "TypeScript": ["typescript", "ts"],
    "React": ["react", "reactjs"],
    "Node.js": ["node.js", "nodejs", "node js"],
    "Git": ["git", "github", "gitlab"],
    "Linux": ["linux", "ubuntu"],
    "ETL": ["etl", "extract transform load"],
    "Data Modeling": ["data modeling", "modélisation de données"],
    "Excel": ["excel", "microsoft excel"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud"],
    "Kafka": ["kafka"],
    "Flask": ["flask"],
    "Django": ["django"],
    "C++": ["c++", "cpp"],
    "Go": ["go", "golang"],
    "C#": ["c#", "csharp"],
    "Snowflake": ["snowflake"],
    "API": ["api", "rest api"],
    "Business Intelligence": ["business intelligence", "bi"],
    "Data Analysis": ["data analysis", "analyse de données"],
    "Statistics": ["statistics", "statistiques"],
    "DevOps": ["devops", "ops"],
    "CI/CD": ["ci/cd", "cicd", "continuous integration"],
    "Terraform": ["terraform"],
    "BigQuery": ["bigquery", "big query"],
}

CANONICAL_SKILLS = sorted(SKILL_ALIASES)


def canonical_skill(skill: str) -> str | None:
    normalized = (skill or "").strip().lower()
    for canonical, aliases in SKILL_ALIASES.items():
        if normalized == canonical.lower():
            return canonical
        for alias in aliases:
            if normalized == alias.lower():
                return canonical
    return None


def normalize_skill_list(skills: list[str] | None) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for skill in skills or []:
        canon = canonical_skill(skill)
        if canon and canon not in seen:
            output.append(canon)
            seen.add(canon)
    return output
