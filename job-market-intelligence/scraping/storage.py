from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class LocalDataLake:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.raw_root = self.root / "raw"
        self.raw_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def stable_hash(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]

    def _date_dir(self, source: str) -> Path:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        folder = self.raw_root / source / today
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def write_raw_json(self, source: str, payload: dict[str, Any], kind: str = "offer") -> Path:
        source_key = source.lower().replace(" ", "-")
        date_dir = self._date_dir(source_key)
        raw_id = payload.get("url") or payload.get("id") or payload.get("title") or "record"
        filename = f"{kind}_{self.stable_hash(str(raw_id))}.json"
        file_path = date_dir / filename
        file_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return file_path

    def write_json(self, relative_path: str, payload: Any) -> Path:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def list_raw_files(self, source: str | None = None) -> list[Path]:
        base = self.raw_root if source is None else self.raw_root / source.lower()
        if not base.exists():
            return []
        return sorted(p for p in base.rglob("*.json") if p.is_file())
