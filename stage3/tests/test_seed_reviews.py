import gzip
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from gym_sync.seed_reviews import seed_all
from gym_sync.storage import SqliteStorage
from gym_sync.tenants import Tenant

GYM_CLUB = "gym-vilnius-mokslininku-g-6a"
LEMON_CLUB = "lemon-gym-vilnius-ozo-g-25"
FOREIGN_CLUB = "sportgates-vilnius-verkiu-g-31c"
TENANTS = {
    "gym-plius": Tenant("gym-plius", "Gym+", frozenset({GYM_CLUB})),
    "lemon-gym": Tenant("lemon-gym", "Lemon Gym", frozenset({LEMON_CLUB})),
}


def write_seed(folder: Path, rows, report):
    database = folder / "source.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE reviews (club_id TEXT, review_id TEXT, rating INTEGER, published_at TEXT, "
                       "text TEXT, author TEXT, owner_reply_text TEXT)")
    connection.executemany("INSERT INTO reviews VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    connection.commit()
    connection.close()
    (folder / "reviews.sqlite3.gz").write_bytes(gzip.compress(database.read_bytes()))
    (folder / "scrape-report.json").write_text(json.dumps(report), encoding="utf-8")


class SeedReviewsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        write_seed(self.folder, [
            (GYM_CLUB, "g1", 5, "2026-09-01", "Puiku", "Ona", ""),
            (GYM_CLUB, "g2", 4, "2026-09-02", "", "Jonas", "Ačiū"),
            (LEMON_CLUB, "l1", 3, "2026-09-03", "Gerai", "Rūta", ""),
            (FOREIGN_CLUB, "f1", 1, "2026-09-04", "Svetimas", "Petras", ""),
        ], {GYM_CLUB: {"displayed_review_count": 2, "scraped_at": "2026-10-01T16:23:34Z"},
            LEMON_CLUB: {"displayed_review_count": 2}})
        self.storage = SqliteStorage()
        self.storage.create_schema()
        self.addCleanup(self.storage.close)

    def stored(self, tenant_id, club):
        with self.storage.session() as session:
            return [review.review_id for review in session.reviews(tenant_id).list_by_club(club)]

    def test_each_tenant_gets_only_its_own_clubs_with_report(self):
        loaded = seed_all(self.storage, TENANTS, self.folder)

        self.assertEqual(loaded, {"gym-plius": 2, "lemon-gym": 1})
        self.assertEqual(sorted(self.stored("gym-plius", GYM_CLUB)), ["g1", "g2"])
        self.assertEqual(self.stored("lemon-gym", LEMON_CLUB), ["l1"])
        with self.storage.session() as session:
            self.assertEqual(session.reviews("lemon-gym").find_report(LEMON_CLUB).displayed_review_count, 2)

    def test_second_start_skips_tenants_that_already_have_data(self):
        seed_all(self.storage, TENANTS, self.folder)

        loaded = seed_all(self.storage, TENANTS, self.folder)

        self.assertEqual(loaded, {"gym-plius": 0, "lemon-gym": 0})
        self.assertEqual(len(self.stored("gym-plius", GYM_CLUB)), 2)


if __name__ == "__main__":
    unittest.main()
