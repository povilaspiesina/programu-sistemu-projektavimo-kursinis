"""Klubų katalogas: pavadinimas, adresas ir miestas (config/clubs.json, sudarytas iš collector/gyms_lt.json)."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

UNKNOWN_CITY = "Kita"


@dataclass(frozen=True)
class ClubInfo:
    club_id: str
    name: str
    address: str
    city: str


def load_club_directory(path: Path) -> Dict[str, ClubInfo]:
    if not Path(path).exists():
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))["clubs"]
    return {club_id: ClubInfo(club_id, entry["name"], entry.get("address", ""), entry.get("city") or UNKNOWN_CITY)
            for club_id, entry in data.items()}


def club_info(directory: Dict[str, ClubInfo], club_id: str) -> ClubInfo:
    """Klubas, kurio kataloge nėra, vis tiek rodomas: pavadinimas = ID, miestas = „Kita“."""
    return directory.get(club_id) or ClubInfo(club_id, club_id, "", UNKNOWN_CITY)
