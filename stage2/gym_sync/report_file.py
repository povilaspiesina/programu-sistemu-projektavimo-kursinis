"""Rinkimo ataskaitos (JSON) nuskaitymas."""

import json
from pathlib import Path
from typing import Dict

from .domain import CollectionReport


def load_reports(path) -> Dict[str, CollectionReport]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {club_id: _to_report(club_id, entry) for club_id, entry in data.items()}


def _to_report(club_id, entry) -> CollectionReport:
    count = entry.get("displayed_review_count")
    if count is not None and (not isinstance(count, int) or count < 0):
        raise ValueError(f"Ataskaitoje klubo {club_id!r} displayed_review_count turi būti neneigiamas sveikas skaičius arba null")
    return CollectionReport(count, entry.get("last_error") or None, entry.get("checked_at"))
