"""Pradiniai duomenys: jau surinkti Google Maps atsiliepimai iš seed/ (lithuanian-gym-reviews archyvas).

Paleidžiant sistemą (`python -m gym_sync.seed`) jie įkeliami į tuščią kliento archyvą per tą patį
ReviewSyncService.sync kaip ir API importas: ta pati validacija, transakcija ir dublikatų taisyklė.
Jei klientas jau turi duomenų, nieko nedaroma, todėl pakartotinis paleidimas archyvo nekeičia.
"""

import csv
import gzip
import io
import json
import sqlite3
import tempfile
from pathlib import Path
from typing import Dict, List

from .report_file import parse_reports
from .sync_service import ReviewSyncService

CSV_COLUMNS = ("club_id", "review_id", "rating", "published_at", "text", "author", "owner_reply_text")


def load_seed_reviews(path: Path) -> Dict[str, List[tuple]]:
    """Grąžina {klubo_id: [eilutės]} iš suspausto SQLite archyvo."""
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "reviews.sqlite3"
        database.write_bytes(gzip.decompress(Path(path).read_bytes()))
        connection = sqlite3.connect(database)
        try:
            return _group_by_club(connection)
        finally:
            connection.close()


def _group_by_club(connection) -> Dict[str, List[tuple]]:
    by_club = {}
    for row in connection.execute(f"SELECT {', '.join(CSV_COLUMNS)} FROM reviews ORDER BY club_id, review_id"):
        by_club.setdefault(row[0], []).append(row)
    return by_club


def to_csv(rows) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    writer.writerows(rows)
    return buffer.getvalue()


def seed_tenant(service: ReviewSyncService, repository, own_clubs, reviews, report) -> int:
    """Įkelia kliento klubus, jei jo archyvas tuščias. Grąžina įkeltų eilučių skaičių (0 – praleista)."""
    own = sorted(own_clubs)
    if any(repository.list_by_club(club) for club in own):
        return 0
    total = 0
    for club in own:
        rows = reviews.get(club, [])
        reports = parse_reports({club: report[club]}) if club in report else {}
        service.sync(to_csv(rows).splitlines(keepends=True), reports)
        total += len(rows)
    return total


def seed_all(storage, tenants, seed_dir: Path) -> Dict[str, int]:
    """Įkelia pradinius duomenis klientams, kurių klubų yra seed/. Grąžina {kliento_id: įkelta}."""
    reviews = load_seed_reviews(seed_dir / "reviews.sqlite3.gz")
    report = json.loads((seed_dir / "scrape-report.json").read_text(encoding="utf-8"))
    loaded = {}
    with storage.session() as session:
        for tenant in tenants.values():
            own_clubs = {club for club in tenant.club_ids if club in reviews or club in report}
            if not own_clubs:
                continue
            repository = session.reviews(tenant.tenant_id)
            service = ReviewSyncService(tenant, repository, session.settings.get(tenant.tenant_id))
            loaded[tenant.tenant_id] = seed_tenant(service, repository, own_clubs, reviews, report)
    return loaded
