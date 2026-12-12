from ml.association_rules import apriori_rules, recommend_missing_skills
from ml import matching
from ml.matching import rank_candidates, score_match
from ml.train_models import build_training_corpus


def test_matching_score_is_explainable_and_bounded(monkeypatch):
    monkeypatch.setattr(
        matching, "_similarities", lambda *_args: (0.25, 0.2, "tfidf-fallback")
    )
    monkeypatch.setattr(matching, "_get_local_embedder", lambda _model_name: None)
    offer = {
        "id": "offer-1",
        "title": "Data Engineer",
        "description": "Build data pipelines with Python and Spark",
        "skills": ["Python", "Spark", "SQL"],
        "required_skills": ["Python", "SQL"],
        "optional_skills": ["Spark"],
        "experience_years": 3,
        "education_level": "Bac+5",
        "city": "Rabat",
        "region": "Rabat-Salé-Kénitra",
        "languages": ["Français"],
    }
    candidate = {
        "id": "candidate-1",
        "role": "Data Engineer",
        "skills": ["Python", "SQL"],
        "experience_years": 4,
        "education_level": "Bac+5",
        "city": "Rabat",
        "region": "Rabat-Salé-Kénitra",
        "languages": ["Français", "Anglais"],
    }
    result = score_match(offer, candidate)
    assert 0 <= result["score"] <= 100
    assert result["skills_in_common"] == ["Python", "SQL"]
    assert result["criteria"]["required_skills"]["score"] == 100
    assert "missing_optional_skills" in result
    assert result["coverage"] < 100
    assert rank_candidates(offer, [candidate, {"id": "empty"}], limit=1)[0]["candidate_id"] == "candidate-1"


def test_matching_does_not_double_count_optional_or_fallback_similarity(monkeypatch):
    monkeypatch.setattr(
        matching, "_similarities", lambda *_args: (0.8, 0.8, "tfidf-fallback")
    )
    offer = {
        "title": "Data Engineer",
        "required_skills": ["Python"],
        "optional_skills": ["Python", "SQL"],
    }
    candidate = {"role": "Data Engineer", "skills": ["Python"]}

    result = score_match(offer, candidate)

    assert "semantic_similarity" not in result["criteria"]
    assert result["criteria"]["required_skills"]["score"] == 100
    assert result["criteria"]["optional_skills"]["score"] == 0
    assert result["coverage"] == 50
    assert result["score"] == 74


def test_matching_ignores_unavailable_criteria(monkeypatch):
    monkeypatch.setattr(
        matching, "_similarities", lambda *_args: (0.0, 0.0, "tfidf-fallback")
    )

    result = score_match({}, {})

    assert result["score"] == 0
    assert result["coverage"] == 0
    assert result["criteria"] == {}


def test_apriori_finds_cooccurrence_and_recommendation():
    offers = [
        {"skills": ["Python", "SQL", "Spark"]},
        {"skills": ["Python", "SQL"]},
        {"skills": ["Python", "Spark"]},
    ]
    rules = apriori_rules(offers, min_support=0.3, min_confidence=0.3)
    assert any(rule["antecedent"] == ["Python"] and "SQL" in rule["consequent"] for rule in rules)
    recs = recommend_missing_skills(
        {"skills": ["Python", "SQL"]},
        {"skills": ["Python"]},
        rules,
        {"SQL": 2},
    )
    assert recs
    assert recs[0]["skill"] == "SQL"


def test_classifier_demo_corpus_has_multiple_examples_per_class():
    texts, labels = build_training_corpus([])
    assert len(texts) == len(labels)
    assert len(set(labels)) >= 5
    assert min(labels.count(label) for label in set(labels)) >= 5
