from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import numpy as np
from sklearn.cluster import DBSCAN, KMeans
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score

def _record_text(record: dict[str, Any], kind: str) -> str:
    if kind == "candidate":
        title = record.get("role", "")
    else:
        title = record.get("title", "")
    parts = [
        str(title or ""),
        str(record.get("description") or record.get("summary") or ""),
        " ".join(str(skill) for skill in record.get("skills", [])),
        str(record.get("sector") or ""),
    ]
    return " ".join(parts)


def cluster_market(
    offers: list[dict[str, Any]],
    candidates: list[dict[str, Any]] | None = None,
    random_state: int = 42,
) -> dict[str, Any]:
    records = [(item, "offer") for item in offers]
    records.extend((item, "candidate") for item in (candidates or []))
    if len(records) < 3:
        raise ValueError("Clustering requires at least three offers/candidate profiles")

    texts = [_record_text(item, kind) for item, kind in records]
    vectorizer = TfidfVectorizer(max_features=256, ngram_range=(1, 2), min_df=1)
    matrix = vectorizer.fit_transform(texts)
    dense = matrix.toarray()
    distinct_count = np.unique(dense, axis=0).shape[0]
    max_k = min(8, len(records) - 1, distinct_count)
    candidates_k = range(2, max_k + 1)
    silhouette_by_k: dict[str, float] = {}
    best_k = 2
    best_score = -1.0
    for k in candidates_k:
        labels = KMeans(n_clusters=k, n_init=10, random_state=random_state).fit_predict(dense)
        if len(set(labels)) < 2 or len(set(labels)) >= len(labels):
            continue
        score = float(silhouette_score(dense, labels))
        silhouette_by_k[str(k)] = round(score, 4)
        if score > best_score:
            best_score, best_k = score, k

    kmeans_labels = KMeans(
        n_clusters=best_k, n_init=10, random_state=random_state
    ).fit_predict(dense)
    dbscan_labels = DBSCAN(eps=0.82, min_samples=2, metric="cosine").fit_predict(matrix)
    components = min(2, dense.shape[0], dense.shape[1])
    if components == 1:
        coordinates = np.column_stack((dense[:, 0], np.zeros(dense.shape[0])))
    else:
        coordinates = PCA(n_components=2, random_state=random_state).fit_transform(dense)

    terms = np.asarray(vectorizer.get_feature_names_out())
    clusters: dict[int, list[int]] = defaultdict(list)
    for index, label in enumerate(kmeans_labels):
        clusters[int(label)].append(index)

    cluster_summary = []
    for cluster_id, indices in sorted(clusters.items()):
        means = dense[indices].mean(axis=0)
        top_indices = np.argsort(means)[::-1][:6]
        cluster_summary.append({
            "cluster": cluster_id,
            "size": len(indices),
            "dominant_terms": [str(terms[i]) for i in top_indices if means[i] > 0],
        })

    points = []
    for index, ((record, kind), xy) in enumerate(zip(records, coordinates)):
        points.append({
            "id": record.get("id"),
            "kind": kind,
            "cluster": int(kmeans_labels[index]),
            "dbscan_cluster": int(dbscan_labels[index]),
            "x": round(float(xy[0]), 6),
            "y": round(float(xy[1]), 6),
        })
    return {
        "items_count": len(records),
        "selected_k": best_k,
        "silhouette_by_k": silhouette_by_k,
        "clusters": cluster_summary,
        "points": points,
    }


def _month_key(value: str) -> str | None:
    return value[:7] if len(value) >= 7 and value[4:5] == "-" else None


def forecast_skill_demand(
    offers: list[dict[str, Any]],
    horizon_months: int = 3,
) -> dict[str, Any]:
    if horizon_months < 1:
        raise ValueError("horizon_months must be at least 1")
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for offer in offers:
        month = _month_key(str(offer.get("publication_date") or ""))
        if month:
            for skill in set(str(value) for value in offer.get("skills", [])):
                counts[skill][month] += 1
    if not counts:
        return {
            "method": "linear_trend",
            "history_months": [],
            "forecast": [],
            "limitation": "Aucune date de publication exploitable.",
        }

    months = sorted({month for per_skill in counts.values() for month in per_skill})
    last_year, last_month = (int(value) for value in months[-1].split("-"))
    future_months = []
    for offset in range(1, horizon_months + 1):
        month_index = last_month + offset
        year = last_year + (month_index - 1) // 12
        month = ((month_index - 1) % 12) + 1
        future_months.append(f"{year:04d}-{month:02d}")

    forecast_rows = []
    for skill, monthly in sorted(counts.items()):
        observed = [int(monthly.get(month, 0)) for month in months]
        x = np.arange(len(months), dtype=float)
        if len(months) >= 2:
            slope, intercept = np.polyfit(x, observed, deg=1)
            predicted = [max(0.0, float(intercept + slope * (len(months) + i))) for i in range(horizon_months)]
        else:
            predicted = [float(observed[-1])] * horizon_months
        forecast_rows.append({
            "skill": skill,
            "observed": dict(zip(months, observed)),
            "forecast": {
                month: round(value, 2) for month, value in zip(future_months, predicted)
            },
            "trend": "up" if len(predicted) and predicted[-1] > observed[-1] else (
                "down" if len(predicted) and predicted[-1] < observed[-1] else "stable"
            ),
        })
    return {
        "method": "linear_trend",
        "history_months": months,
        "forecast": forecast_rows,
        "limitation": (
            "Historique inférieur à six mois : tendance exploratoire, non adaptée "
            "à une décision opérationnelle."
            if len(months) < 6 else None
        ),
    }


def summarize_market(offers: list[dict[str, Any]]) -> dict[str, Any]:
    skill_counts = Counter(
        skill for offer in offers for skill in set(offer.get("skills") or [])
    )
    sector_counts = Counter(str(offer.get("sector") or "Non spécifié") for offer in offers)
    region_counts = Counter(str(offer.get("region") or "Non spécifiée") for offer in offers)
    salary_values = [
        (float(offer["salary_min_mad"]) + float(offer["salary_max_mad"])) / 2
        for offer in offers
        if offer.get("salary_min_mad") is not None and offer.get("salary_max_mad") is not None
    ]
    return {
        "offers_count": len(offers),
        "top_skills": skill_counts.most_common(20),
        "by_sector": dict(sector_counts.most_common()),
        "by_region": dict(region_counts.most_common()),
        "salary_mad": {
            "count": len(salary_values),
            "mean": round(float(np.mean(salary_values)), 2) if salary_values else None,
            "median": round(float(np.median(salary_values)), 2) if salary_values else None,
        },
    }
