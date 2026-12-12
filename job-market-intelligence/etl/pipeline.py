from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path
from typing import Any

from etl.normalization import dedupe_key, is_duplicate, normalize_offer


def load_raw_offers(lake_root: str | Path) -> list[dict[str, Any]]:
    root = Path(lake_root)
    files = sorted(root.glob("raw/**/*.json"))
    offers: list[dict[str, Any]] = []
    for file in files:
        try:
            payload = json.loads(file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(payload, list):
            offers.extend([item for item in payload if isinstance(item, dict)])
        elif isinstance(payload, dict):
            if payload.get("title") or payload.get("id"):
                if file.name.startswith("fallback_offer_"):
                    payload.setdefault("data_quality", "fallback")
                offers.append(payload)
    summary_path = root / "scraping_summary.json"
    if summary_path.exists():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            summary = {}
        current_ids = summary.get("catalog_offer_ids")
        if isinstance(current_ids, list):
            current_id_set = {str(offer_id) for offer_id in current_ids}
            offers = [offer for offer in offers if str(offer.get("id")) in current_id_set]
    return offers


def run_phase2(
    lake_root: str | Path = "data_lake",
    output_path: str | Path | None = None,
    include_non_real: bool = False,
) -> list[dict[str, Any]]:
    raw_offers = load_raw_offers(lake_root)
    cleaned: list[dict[str, Any]] = []
    seen: dict[str, dict[str, Any]] = {}
    for raw_offer in raw_offers:
        if not include_non_real and raw_offer.get("data_quality") != "real":
            continue
        normalized = normalize_offer(raw_offer)
        if is_duplicate(normalized, seen):
            continue
        cleaned.append(normalized)
        seen[dedupe_key(normalized)] = normalized

    result_path = Path(output_path) if output_path is not None else Path(lake_root) / "processed" / "offers_clean.json"
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
    return cleaned


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Nettoyage et normalisation des offres pour la phase 2.")
    parser.add_argument("--lake-root", default="data_lake", help="Dossier racine du Data Lake")
    parser.add_argument("--output", default="data_lake/processed/offers_clean.json", help="Chemin du résultat nettoyé")
    parser.add_argument(
        "--include-non-real",
        action="store_true",
        help="Inclure les offres de démonstration et à l'origine non vérifiée",
    )
    args = parser.parse_args()
    offers = run_phase2(
        lake_root=args.lake_root,
        output_path=args.output,
        include_non_real=args.include_non_real,
    )
    print(f"Processed {len(offers)} unique offers after phase 2 normalization.")
