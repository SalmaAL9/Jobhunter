from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

LOGGER = logging.getLogger(__name__)

UNKNOWN_VALUES = {
    "",
    "n/a",
    "na",
    "non précisé",
    "non précisée",
    "non spécifié",
    "non spécifiée",
    "région à préciser",
    "unknown",
}

DEFAULT_WEIGHTS = {
    "semantic_similarity": 0.20,
    "tfidf_similarity": 0.15,
    "required_skills": 0.25,
    "optional_skills": 0.10,
    "experience": 0.10,
    "education": 0.08,
    "location": 0.07,
    "languages": 0.05,
}

EDUCATION_RANK = {
    "Bac+2": 2,
    "Bac+3": 3,
    "Bac+5": 5,
    "Ingénieur": 5,
    "Master": 5,
    "Doctorat": 8,
}

_EMBEDDER: Any | None = None
_EMBEDDER_CHECKED = False


def _normalized_set(values: Any) -> set[str]:
    if not isinstance(values, (list, tuple, set)):
        return set()
    return {str(value).strip().casefold() for value in values if str(value).strip()}


def _string_values(values: Any) -> list[str]:
    if not isinstance(values, (list, tuple, set)):
        return []
    return [str(value) for value in values if str(value).strip()]


def _known_value(value: Any) -> str:
    normalized = str(value or "").strip()
    return "" if normalized.casefold() in UNKNOWN_VALUES else normalized


def _text_for_offer(offer: dict[str, Any]) -> str:
    return " ".join(
        str(offer.get(key) or "")
        for key in ("title", "description", "sector", "education_level")
    )


def _text_for_candidate(candidate: dict[str, Any]) -> str:
    return " ".join(
        [
            str(candidate.get("role") or ""),
            str(candidate.get("summary") or ""),
            " ".join(_string_values(candidate.get("skills"))),
            " ".join(_string_values(candidate.get("languages"))),
            str(candidate.get("education_level") or ""),
        ]
    )


def _get_local_embedder(model_name: str) -> Any | None:
    global _EMBEDDER, _EMBEDDER_CHECKED
    if _EMBEDDER_CHECKED:
        return _EMBEDDER
    _EMBEDDER_CHECKED = True
    try:
        from sentence_transformers import SentenceTransformer

        _EMBEDDER = SentenceTransformer(model_name, local_files_only=True)
    except (ImportError, OSError, ValueError):
        LOGGER.info(
            "SentenceTransformer model %s is not installed in the local cache; "
            "matching uses a TF-IDF semantic proxy.",
            model_name,
        )
    return _EMBEDDER


def _similarities(offer_text: str, candidate_text: str, model_name: str) -> tuple[float, float, str]:
    if not offer_text.strip() or not candidate_text.strip():
        return 0.0, 0.0, "tfidf-fallback"
    corpus = [offer_text or " ", candidate_text or " "]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    tfidf = float(cosine_similarity(vectorizer.fit_transform(corpus))[0, 1])

    embedder = _get_local_embedder(model_name)
    if embedder is not None:
        vectors = embedder.encode(corpus, normalize_embeddings=True)
        semantic = float(vectors[0] @ vectors[1])
        return max(0.0, semantic), tfidf, "sentence-transformers"

    return tfidf, tfidf, "tfidf-fallback"


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 1.0


def _normalized_weights(config: MatchingConfig | None) -> tuple[MatchingConfig, dict[str, float]]:
    settings = config or MatchingConfig()
    weights = dict(settings.weights or DEFAULT_WEIGHTS)
    if set(weights) != set(DEFAULT_WEIGHTS):
        raise ValueError(f"Matching weights must contain exactly: {sorted(DEFAULT_WEIGHTS)}")
    if any(value < 0 for value in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Matching weights must be non-negative with a positive total")
    total_weight = sum(weights.values())
    return settings, {key: value / total_weight for key, value in weights.items()}


@dataclass(frozen=True)
class MatchingConfig:
    weights: dict[str, float] | None = None
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def score_match(
    offer: dict[str, Any],
    candidate: dict[str, Any],
    config: MatchingConfig | None = None,
) -> dict[str, Any]:
    """Score one candidate against one offer and explain every weighted criterion."""
    settings, weights = _normalized_weights(config)
    offer_text = _text_for_offer(offer)
    candidate_text = _text_for_candidate(candidate)
    semantic, tfidf, similarity_method = _similarities(
        offer_text, candidate_text, settings.embedding_model
    )
    return _score_with_similarities(
        offer, candidate, weights, semantic, tfidf, similarity_method
    )


def _score_with_similarities(
    offer: dict[str, Any],
    candidate: dict[str, Any],
    weights: dict[str, float],
    semantic: float,
    tfidf: float,
    similarity_method: str,
) -> dict[str, Any]:
    candidate_skill_values = _string_values(candidate.get("skills"))
    required_values = _string_values(offer.get("required_skills"))
    optional_values = _string_values(offer.get("optional_skills"))
    offer_skill_values = _string_values(offer.get("skills"))
    candidate_skills = _normalized_set(candidate_skill_values)
    required = _normalized_set(required_values)
    optional = _normalized_set(optional_values)
    all_offer_skills = _normalized_set(offer_skill_values)
    skill_display = {
        skill.casefold(): skill
        for skill in (*offer_skill_values, *required_values, *optional_values)
    }
    if not required and not optional:
        required = all_offer_skills
    elif not optional:
        optional = all_offer_skills - required
    optional -= required

    shared = candidate_skills & (required | optional)
    missing_required = sorted(required - candidate_skills)
    missing_optional = sorted(optional - candidate_skills)
    criteria: dict[str, float] = {}
    has_text = bool(_text_for_offer(offer).strip() and _text_for_candidate(candidate).strip())
    if has_text:
        if similarity_method == "sentence-transformers":
            criteria["semantic_similarity"] = semantic
        criteria["tfidf_similarity"] = tfidf
    if required:
        criteria["required_skills"] = _ratio(len(candidate_skills & required), len(required))
    if optional:
        criteria["optional_skills"] = _ratio(len(candidate_skills & optional), len(optional))

    required_experience = offer.get("experience_years")
    candidate_experience = candidate.get("experience_years")
    if required_experience is not None and candidate_experience is not None:
        required_years = float(required_experience)
        candidate_years = float(candidate_experience)
        criteria["experience"] = (
            1.0 if required_years <= 0
            else min(1.0, max(0.0, candidate_years / required_years))
        )

    offer_education = _known_value(offer.get("education_level"))
    candidate_education = _known_value(candidate.get("education_level"))
    required_rank = EDUCATION_RANK.get(offer_education, 0)
    candidate_rank = EDUCATION_RANK.get(candidate_education, 0)
    if required_rank and candidate_rank:
        criteria["education"] = (
            1.0 if candidate_rank >= required_rank else candidate_rank / required_rank
        )

    offer_city = _known_value(offer.get("city")).casefold()
    offer_region = _known_value(offer.get("region")).casefold()
    candidate_city = _known_value(candidate.get("city")).casefold()
    candidate_region = _known_value(candidate.get("region")).casefold()
    if (offer_city and candidate_city) or (offer_region and candidate_region):
        criteria["location"] = (
            1.0 if offer_city and candidate_city and candidate_city == offer_city
            else 0.75 if offer_region and candidate_region and candidate_region == offer_region
            else 0.0
        )

    required_languages = _normalized_set(offer.get("languages"))
    candidate_languages = _normalized_set(candidate.get("languages"))
    if required_languages:
        criteria["languages"] = _ratio(
            len(required_languages & candidate_languages), len(required_languages)
        )

    available_weight = sum(weights[name] for name in criteria)
    coverage = available_weight
    scoring_weights = (
        {name: weights[name] / available_weight for name in criteria}
        if available_weight
        else {}
    )
    score = sum(criteria[name] * scoring_weights[name] for name in scoring_weights) * 100
    details = {
        name: {
            "score": round(criteria[name] * 100, 2),
            "weight": round(scoring_weights[name] * 100, 2),
            "contribution": round(criteria[name] * scoring_weights[name] * 100, 2),
        }
        for name in scoring_weights
    }
    return {
        "offer_id": offer.get("id"),
        "candidate_id": candidate.get("id"),
        "score": round(score, 2),
        "coverage": round(coverage * 100, 2),
        "criteria": details,
        "similarity_method": similarity_method,
        "skills_in_common": sorted(skill_display.get(skill, skill) for skill in shared),
        "missing_required_skills": sorted(
            skill_display.get(skill, skill) for skill in missing_required
        ),
        "missing_optional_skills": sorted(
            skill_display.get(skill, skill) for skill in missing_optional
        ),
    }


def rank_candidates(
    offer: dict[str, Any],
    candidates: list[dict[str, Any]],
    limit: int = 20,
    config: MatchingConfig | None = None,
) -> list[dict[str, Any]]:
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if not candidates:
        return []

    settings, weights = _normalized_weights(config)
    offer_text = _text_for_offer(offer)
    candidate_texts = [_text_for_candidate(candidate) for candidate in candidates]
    corpus = [offer_text, *candidate_texts]
    if offer_text.strip():
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        matrix = vectorizer.fit_transform([text or " " for text in corpus])
        tfidf_similarities = cosine_similarity(matrix[:1], matrix[1:])[0]
    else:
        tfidf_similarities = [0.0] * len(candidates)

    embedder = _get_local_embedder(settings.embedding_model)
    if embedder is not None:
        vectors = embedder.encode(corpus, normalize_embeddings=True)
        semantic_similarities = vectors[1:] @ vectors[0]
        semantic_method = "sentence-transformers"
    else:
        semantic_similarities = tfidf_similarities
        semantic_method = "tfidf-fallback"

    ranked = [
        _score_with_similarities(
            offer,
            candidate,
            weights,
            max(0.0, float(semantic)),
            float(tfidf),
            semantic_method,
        )
        for candidate, semantic, tfidf in zip(
            candidates, semantic_similarities, tfidf_similarities
        )
    ]
    ranked.sort(key=lambda result: result["score"], reverse=True)
    return ranked[:limit]
