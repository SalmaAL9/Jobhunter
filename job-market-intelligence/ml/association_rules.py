from __future__ import annotations

from itertools import combinations
from typing import Any


def apriori_rules(
    offers: list[dict[str, Any]],
    min_support: float = 0.1,
    min_confidence: float = 0.3,
    max_itemset_size: int = 3,
) -> list[dict[str, Any]]:
    """Mine skill co-occurrence rules, preferring mlxtend with a local fallback."""
    if not 0 < min_support <= 1:
        raise ValueError("min_support must be in (0, 1]")
    if not 0 <= min_confidence <= 1:
        raise ValueError("min_confidence must be in [0, 1]")
    if max_itemset_size < 2:
        raise ValueError("max_itemset_size must be at least 2")
    transactions = [
        frozenset(str(skill) for skill in offer.get("skills", []) if str(skill).strip())
        for offer in offers
    ]
    if not transactions:
        return []

    try:
        import pandas as pd
        from mlxtend.frequent_patterns import apriori
        from mlxtend.preprocessing import TransactionEncoder
    except ImportError:
        return _local_apriori_rules(
            transactions, min_support, min_confidence, max_itemset_size
        )

    if not any(transactions):
        return []
    encoder = TransactionEncoder()
    encoded = encoder.fit(transactions).transform(transactions)
    transaction_frame = pd.DataFrame(encoded, columns=encoder.columns_)
    frequent = apriori(
        transaction_frame,
        min_support=min_support,
        use_colnames=True,
        max_len=max_itemset_size,
    )
    if len(frequent) < 2:
        return []
    itemset_support = {
        frozenset(row.itemsets): float(row.support)
        for row in frequent.itertuples()
    }
    rules = _rules_from_frequent_itemsets(
        itemset_support, min_confidence, max_itemset_size
    )
    rules.sort(key=lambda rule: (rule["lift"], rule["confidence"], rule["support"]), reverse=True)
    return rules


def _local_apriori_rules(
    transactions: list[frozenset[str]],
    min_support: float,
    min_confidence: float,
    max_itemset_size: int,
) -> list[dict[str, Any]]:
    total = len(transactions)
    itemsets: dict[frozenset[str], int] = {}
    items = sorted(set().union(*transactions))
    for size in range(1, min(max_itemset_size, len(items)) + 1):
        for combination in combinations(items, size):
            itemset = frozenset(combination)
            count = sum(itemset.issubset(transaction) for transaction in transactions)
            if count / total >= min_support:
                itemsets[itemset] = count

    return _rules_from_frequent_itemsets(
        {itemset: count / total for itemset, count in itemsets.items()},
        min_confidence,
        max_itemset_size,
    )


def _rules_from_frequent_itemsets(
    itemset_support: dict[frozenset[str], float],
    min_confidence: float,
    max_itemset_size: int,
) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for itemset, support in itemset_support.items():
        if len(itemset) < 2 or len(itemset) > max_itemset_size:
            continue
        for antecedent_size in range(1, len(itemset)):
            for antecedent_tuple in combinations(sorted(itemset), antecedent_size):
                antecedent = frozenset(antecedent_tuple)
                consequent = itemset - antecedent
                antecedent_support = itemset_support.get(antecedent, 0.0)
                consequent_support = itemset_support.get(consequent, 0.0)
                if not antecedent_support or not consequent_support:
                    continue
                confidence = support / antecedent_support
                if confidence < min_confidence:
                    continue
                rules.append({
                    "antecedent": sorted(antecedent),
                    "consequent": sorted(consequent),
                    "support": round(support, 4),
                    "confidence": round(confidence, 4),
                    "lift": round(confidence / consequent_support, 4),
                })
    rules.sort(key=lambda rule: (rule["lift"], rule["confidence"], rule["support"]), reverse=True)
    return rules


def recommend_missing_skills(
    offer: dict[str, Any],
    candidate: dict[str, Any],
    rules: list[dict[str, Any]],
    market_frequency: dict[str, int],
) -> list[dict[str, Any]]:
    known = {str(skill).casefold() for skill in candidate.get("skills", [])}
    target_skills = {
        str(skill).casefold() for skill in (offer.get("skills") or [])
    } - known
    recommendations: dict[str, dict[str, Any]] = {}
    for rule in rules:
        if {value.casefold() for value in rule["antecedent"]} <= known:
            for skill in rule["consequent"]:
                if skill.casefold() not in target_skills:
                    continue
                existing = recommendations.get(skill)
                if existing is None or rule["lift"] > existing["lift"]:
                    recommendations[skill] = {
                        "skill": skill,
                        "lift": rule["lift"],
                        "confidence": rule["confidence"],
                        "market_frequency": int(market_frequency.get(skill, 0)),
                    }
    return sorted(
        recommendations.values(),
        key=lambda item: (item["market_frequency"], item["lift"], item["confidence"]),
        reverse=True,
    )
