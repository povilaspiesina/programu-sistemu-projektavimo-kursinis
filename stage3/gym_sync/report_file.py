"""Rinkimo ataskaitos (JSON) nuskaitymas iš failo (CLI) arba iš API užklausos turinio."""

import json
from pathlib import Path
from typing import Dict

from .domain import CollectionReport


def load_reports(path) -> Dict[str, CollectionReport]:
    return parse_reports(json.loads(Path(path).read_text(encoding="utf-8")))


def parse_reports(data) -> Dict[str, CollectionReport]:
    if not isinstance(data, dict):
        raise ValueError("Ataskaita turi būti JSON objektas {klubo_id: {...}}")
    return {club_id: _to_report(club_id, entry) for club_id, entry in data.items()}


def _to_report(club_id, entry) -> CollectionReport:
    if not isinstance(entry, dict):
        raise ValueError(f"Ataskaitoje klubo {club_id!r} įrašas turi būti JSON objektas")
    count = entry.get("displayed_review_count")
    if count is not None and (isinstance(count, bool) or not isinstance(count, int) or count < 0):
        raise ValueError(f"Ataskaitoje klubo {club_id!r} displayed_review_count turi būti neneigiamas sveikas skaičius arba null")
    checked_at = entry.get("checked_at") or entry.get("scraped_at")
    return CollectionReport(count, entry.get("last_error") or None, checked_at)
