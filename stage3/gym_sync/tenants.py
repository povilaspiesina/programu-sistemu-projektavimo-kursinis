"""Klientai (tenants) ir jiems priklausantys klubai."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, FrozenSet


@dataclass(frozen=True)
class Tenant:
    tenant_id: str
    name: str
    club_ids: FrozenSet[str]

    def owns(self, club_id: str) -> bool:
        return club_id in self.club_ids


def load_tenants(path: Path) -> Dict[str, Tenant]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        tenant_id: Tenant(tenant_id, entry["name"], frozenset(entry["clubs"]))
        for tenant_id, entry in data["tenants"].items()
    }
