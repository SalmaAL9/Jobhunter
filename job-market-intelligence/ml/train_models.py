from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.base import clone
from sklearn.ensemble import (
    GradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    r2_score,
)
from sklearn.model_selection import (
    KFold,
    StratifiedKFold,
    cross_val_score,
)
from sklearn.naive_bayes import MultinomialNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier

from ml.association_rules import apriori_rules
from ml.market_analysis import cluster_market, forecast_skill_demand, summarize_market

LOGGER = logging.getLogger(__name__)
RANDOM_STATE = 42

ROLE_SKILLS = {
    "Data Analyst": ["SQL", "Power BI", "Excel", "Pandas", "Tableau"],
    "Data Scientist": ["Python", "Pandas", "Machine Learning", "Scikit-learn", "Statistics"],
    "Data Engineer": ["Python", "SQL", "Spark", "Kafka", "Airflow", "ETL"],
    "Software Developer": ["Python", "Java", "JavaScript", "Git", "API"],
    "DevOps": ["Docker", "Kubernetes", "Linux", "Terraform", "CI/CD", "AWS"],
    "Business Intelligence": ["SQL", "Power BI", "Tableau", "Data Modeling", "Excel"],
    "Cybersecurity": ["Linux", "Python", "Network Security", "SIEM", "Security"],
    "Product Analyst": ["SQL", "Excel", "A/B Testing", "Data Analysis", "Product"],
}

ROLE_KEYWORDS = {
    "Data Analyst": ("data analyst", "analyste de données", "data analytics"),
    "Data Scientist": ("data scientist", "machine learning", "scientist"),
    "Data Engineer": ("data engineer", "data engineering", "ingénieur data"),
    "Software Developer": ("developer", "développeur", "software", "full stack", "python"),
    "DevOps": ("devops", "sre", "cloud engineer"),
    "Business Intelligence": ("business intelligence", "bi analyst", "analyste bi"),
    "Cybersecurity": ("cybersecurity", "cybersécurité", "security analyst"),
    "Product Analyst": ("product analyst", "product analyste"),
}

TEMPLATES = [
    "Recrutement de {role}. Compétences requises : {skills}. Missions de développement, analyse et amélioration des outils.",
    "Nous cherchons un profil {role} maîtrisant {skills}. Conception de solutions métier, travail en équipe et documentation.",
    "Poste {role} : expérience en {skills}. Responsabilités : concevoir, maintenir et optimiser les projets numériques.",
    "Offre d'emploi {role} avec expertise {skills}. Bac+5 souhaité, environnement agile et projets au Maroc.",
    "Entreprise marocaine recrute {role}. Outils principaux : {skills}. Analyse des besoins et livraison de solutions.",
]


def load_json(path: str | Path) -> Any:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Dataset not found: {source}")
    return json.loads(source.read_text(encoding="utf-8"))


def _offer_text(offer: dict[str, Any]) -> str:
    return " ".join(
        [
            str(offer.get("title") or ""),
            str(offer.get("description") or ""),
            " ".join(str(skill) for skill in offer.get("skills", [])),
            str(offer.get("sector") or ""),
        ]
    )


def _classify_role(offer: dict[str, Any]) -> str:
    title = str(offer.get("title") or "").casefold()
    for label, keywords in ROLE_KEYWORDS.items():
        if any(keyword in title for keyword in keywords):
            return label
    return "Software Developer"


def build_training_corpus(offers: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    texts: list[str] = []
    labels: list[str] = []
    for role, skills in ROLE_SKILLS.items():
        for index, template in enumerate(TEMPLATES):
            rotated_skills = skills[index % len(skills):] + skills[:index % len(skills)]
            texts.append(template.format(role=role, skills=", ".join(rotated_skills)))
            labels.append(role)
    for offer in offers:
        if offer.get("title"):
            texts.append(_offer_text(offer))
            labels.append(_classify_role(offer))
    return texts, labels


def train_classifier(offers: list[dict[str, Any]], output_dir: Path) -> dict[str, Any]:
    texts, labels = build_training_corpus(offers)
    classifiers = {
        "naive_bayes": MultinomialNB(),
        "svm": LinearSVC(random_state=RANDOM_STATE),
        "knn": KNeighborsClassifier(n_neighbors=3),
        "decision_tree": DecisionTreeClassifier(max_depth=12, random_state=RANDOM_STATE),
        "random_forest": RandomForestClassifier(
            n_estimators=150, random_state=RANDOM_STATE, class_weight="balanced"
        ),
    }
    label_counts = Counter(labels)
    folds = min(5, min(label_counts.values()))
    if folds < 2:
        raise ValueError("Classification requires at least two examples per job category")
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=RANDOM_STATE)
    comparisons: dict[str, Any] = {}
    best_name = ""
    best_f1 = -1.0
    for name, classifier in classifiers.items():
        candidate_pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=5000, sublinear_tf=True)),
            ("classifier", classifier),
        ])
        scores = cross_val_score(
            candidate_pipeline, texts, labels, cv=cv, scoring="f1_macro", n_jobs=None
        )
        comparisons[name] = {
            "f1_macro_mean": round(float(scores.mean()), 4),
            "f1_macro_std": round(float(scores.std()), 4),
            "folds": folds,
        }
        if scores.mean() > best_f1:
            best_name, best_f1 = name, float(scores.mean())

    best_model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=5000, sublinear_tf=True)),
        ("classifier", classifiers[best_name]),
    ])
    best_model.fit(texts, labels)
    predicted = best_model.predict(texts)
    classes = sorted(set(labels))
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_model, output_dir / "job_category_classifier.joblib")
    return {
        "selected_model": best_name,
        "training_examples": len(texts),
        "training_source": "deterministic role templates plus available cleaned offers",
        "cross_validation": comparisons,
        "training_metrics": {
            "accuracy": round(float(accuracy_score(labels, predicted)), 4),
            "f1_macro": round(float(f1_score(labels, predicted, average="macro")), 4),
            "confusion_matrix": confusion_matrix(labels, predicted, labels=classes).tolist(),
            "labels": classes,
        },
        "limitation": (
            "La validation croisée mesure d'abord la cohérence des exemples synthétiques "
            "et ne remplace pas une évaluation sur des offres réelles annotées."
        ),
    }


def _regression_features(offer: dict[str, Any]) -> dict[str, Any]:
    features: dict[str, Any] = {
        "text": _offer_text(offer),
        "sector": str(offer.get("sector") or "unknown"),
        "city": str(offer.get("city") or "unknown"),
        "contract": str(offer.get("contract_type") or "unknown"),
        "education": str(offer.get("education_level") or "unknown"),
        "experience": float(offer.get("experience_years") or 0),
    }
    for skill in offer.get("skills", []):
        features[f"skill:{skill}"] = 1.0
    return features


def train_salary_regressor(
    offers: list[dict[str, Any]], output_dir: Path
) -> dict[str, Any]:
    priced = [
        offer for offer in offers
        if offer.get("salary_min_mad") is not None and offer.get("salary_max_mad") is not None
    ]
    if len(priced) < 3:
        return {
            "trained": False,
            "samples": len(priced),
            "limitation": "Au moins trois offres avec salaire sont nécessaires pour une démonstration de régression.",
        }
    features = [_regression_features(offer) for offer in priced]
    target = np.asarray([
        (float(offer["salary_min_mad"]) + float(offer["salary_max_mad"])) / 2
        for offer in priced
    ])
    models = {
        "random_forest": RandomForestRegressor(
            n_estimators=150, min_samples_leaf=1, random_state=RANDOM_STATE
        ),
        "gradient_boosting": GradientBoostingRegressor(random_state=RANDOM_STATE),
    }
    vectorizer = DictVectorizer(sparse=False)
    matrix = vectorizer.fit_transform(features)
    folds = min(3, len(priced))
    cv = KFold(n_splits=folds, shuffle=True, random_state=RANDOM_STATE)
    comparisons: dict[str, Any] = {}
    best_name = ""
    best_mae = float("inf")
    for name, model in models.items():
        fold_maes: list[float] = []
        for train_indices, test_indices in cv.split(matrix):
            fold_model = clone(model)
            fold_model.fit(matrix[train_indices], target[train_indices])
            predictions = fold_model.predict(matrix[test_indices])
            fold_maes.append(float(mean_absolute_error(target[test_indices], predictions)))
        cv_mae = float(np.mean(fold_maes))
        comparisons[name] = {"cv_mae_mad": round(cv_mae, 2), "folds": folds}
        if cv_mae < best_mae:
            best_name, best_mae = name, cv_mae

    chosen_model = models[best_name]
    chosen_model.fit(matrix, target)
    training_predictions = chosen_model.predict(matrix)
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"vectorizer": vectorizer, "regressor": chosen_model},
        output_dir / "salary_regressor.joblib",
    )
    return {
        "trained": True,
        "selected_model": best_name,
        "samples": len(priced),
        "target": "midpoint of salary_min_mad and salary_max_mad",
        "metrics": {
            "cv_mae_mad": round(best_mae, 2),
            "training_mae_mad": round(float(mean_absolute_error(target, training_predictions)), 2),
            "training_r2": round(float(r2_score(target, training_predictions)), 4),
        },
        "comparisons": comparisons,
        "limitation": (
            "Petit échantillon de démonstration : les performances ne sont pas "
            "représentatives du marché. Le R2 d'entraînement n'est pas une estimation "
            "de généralisation."
        ),
    }


def train_all(
    offers_path: str | Path,
    candidates_path: str | Path,
    output_dir: str | Path = "ml/artifacts",
) -> dict[str, Any]:
    offers = load_json(offers_path)
    candidates = load_json(candidates_path)
    if not isinstance(offers, list) or not isinstance(candidates, list):
        raise ValueError("Offers and candidates datasets must be JSON arrays")

    artifacts = Path(output_dir)
    artifacts.mkdir(parents=True, exist_ok=True)
    classification = train_classifier(offers, artifacts)
    regression = train_salary_regressor(offers, artifacts)
    market = summarize_market(offers)
    clusters = cluster_market(offers, candidates)
    forecast = forecast_skill_demand(offers)
    rules = apriori_rules(offers, min_support=0.2, min_confidence=0.25)
    report = {
        "classification": classification,
        "salary_regression": regression,
        "market_summary": market,
        "clustering": clusters,
        "skill_demand_forecast": forecast,
        "association_rules": rules,
    }
    (artifacts / "training_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Entraîne les modèles ML de la phase 4.")
    parser.add_argument("--offers", default="data_lake/processed/offers_clean.json")
    parser.add_argument("--candidates", default="data_lake/candidates/synthetic_candidates.json")
    parser.add_argument("--output-dir", default="ml/artifacts")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = train_all(args.offers, args.candidates, args.output_dir)
    print(json.dumps({
        "classifier": result["classification"]["selected_model"],
        "salary_model_trained": result["salary_regression"]["trained"],
        "cluster_count": result["clustering"]["selected_k"],
        "association_rules": len(result["association_rules"]),
        "report": str(Path(args.output_dir) / "training_report.json"),
    }, ensure_ascii=False, indent=2))
