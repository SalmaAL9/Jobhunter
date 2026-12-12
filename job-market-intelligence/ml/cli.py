from __future__ import annotations

import argparse
import json
from collections import Counter
from typing import Any

import joblib

from ml.association_rules import apriori_rules, recommend_missing_skills
from ml.matching import rank_candidates, score_match
from ml.train_models import _offer_text, _regression_features, load_json


def _find_by_id(records: list[dict[str, Any]], record_id: str) -> dict[str, Any]:
    for record in records:
        if str(record.get("id")) == record_id:
            return record
    raise ValueError(f"No record found with id={record_id}")


def match_command(args: argparse.Namespace) -> dict[str, Any]:
    offers = load_json(args.offers)
    candidates = load_json(args.candidates)
    offer = _find_by_id(offers, args.offer_id)
    if args.candidate_id:
        candidate = _find_by_id(candidates, args.candidate_id)
        return score_match(offer, candidate)
    return {"offer_id": args.offer_id, "matches": rank_candidates(offer, candidates, args.limit)}


def recommend_command(args: argparse.Namespace) -> dict[str, Any]:
    offers = load_json(args.offers)
    candidates = load_json(args.candidates)
    offer = _find_by_id(offers, args.offer_id)
    candidate = _find_by_id(candidates, args.candidate_id)
    rules = apriori_rules(offers, min_support=args.min_support, min_confidence=args.min_confidence)
    frequency = Counter(
        skill for item in offers for skill in set(item.get("skills", []))
    )
    recommendations = recommend_missing_skills(offer, candidate, rules, frequency)

    baseline = score_match(offer, candidate)["score"]
    for recommendation in recommendations:
        improved_candidate = dict(candidate)
        improved_candidate["skills"] = [
            *candidate.get("skills", []),
            recommendation["skill"],
        ]
        recommendation["estimated_score_gain"] = round(
            max(0.0, score_match(offer, improved_candidate)["score"] - baseline), 2
        )
    recommendations.sort(
        key=lambda item: (
            item["estimated_score_gain"],
            item["market_frequency"],
            item["lift"],
        ),
        reverse=True,
    )
    return {
        "offer_id": args.offer_id,
        "candidate_id": args.candidate_id,
        "current_match_score": baseline,
        "recommendations": recommendations,
    }


def predict_category_command(args: argparse.Namespace) -> dict[str, Any]:
    offers = load_json(args.offers)
    offer = _find_by_id(offers, args.offer_id)
    model_path = args.model
    model = joblib.load(model_path)
    prediction = str(model.predict([_offer_text(offer)])[0])
    return {"offer_id": args.offer_id, "predicted_category": prediction, "model": model_path}


def predict_salary_command(args: argparse.Namespace) -> dict[str, Any]:
    offers = load_json(args.offers)
    offer = _find_by_id(offers, args.offer_id)
    bundle = joblib.load(args.model)
    features = bundle["vectorizer"].transform([_regression_features(offer)])
    prediction = float(bundle["regressor"].predict(features)[0])
    return {
        "offer_id": args.offer_id,
        "predicted_salary_midpoint_mad": round(prediction, 2),
        "model": args.model,
        "warning": "Estimation exploratoire issue d'un petit échantillon de démonstration.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Matching et recommandations de compétences.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    match_parser = subparsers.add_parser("match", help="Calculer un score ou classer les candidats pour une offre")
    match_parser.add_argument("--offers", default="data_lake/processed/offers_clean.json")
    match_parser.add_argument("--candidates", default="data_lake/candidates/synthetic_candidates.json")
    match_parser.add_argument("--offer-id", required=True)
    match_parser.add_argument("--candidate-id")
    match_parser.add_argument("--limit", type=int, default=20)
    match_parser.set_defaults(handler=match_command)

    recommend_parser = subparsers.add_parser("recommend-skills", help="Recommander des compétences manquantes")
    recommend_parser.add_argument("--offers", default="data_lake/processed/offers_clean.json")
    recommend_parser.add_argument("--candidates", default="data_lake/candidates/synthetic_candidates.json")
    recommend_parser.add_argument("--offer-id", required=True)
    recommend_parser.add_argument("--candidate-id", required=True)
    recommend_parser.add_argument("--min-support", type=float, default=0.2)
    recommend_parser.add_argument("--min-confidence", type=float, default=0.25)
    recommend_parser.set_defaults(handler=recommend_command)

    category_parser = subparsers.add_parser("predict-category", help="Prédire la catégorie métier d'une offre")
    category_parser.add_argument("--offers", default="data_lake/processed/offers_clean.json")
    category_parser.add_argument("--offer-id", required=True)
    category_parser.add_argument("--model", default="ml/artifacts/job_category_classifier.joblib")
    category_parser.set_defaults(handler=predict_category_command)

    salary_parser = subparsers.add_parser("predict-salary", help="Estimer le salaire médian d'une offre")
    salary_parser.add_argument("--offers", default="data_lake/processed/offers_clean.json")
    salary_parser.add_argument("--offer-id", required=True)
    salary_parser.add_argument("--model", default="ml/artifacts/salary_regressor.joblib")
    salary_parser.set_defaults(handler=predict_salary_command)

    args = parser.parse_args()
    result = args.handler(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
