"""PostgreSQL saugyklos testai. Vykdomi tik nustačius TEST_DATABASE_URL (pvz., docker compose aplinkoje)."""

import os
import unittest

import psycopg

from gym_sync.domain import CollectionReport, CoverageStatus, ImportValidationError
from gym_sync.settings import TenantSettings
from gym_sync.storage import PostgresStorage
from gym_sync.sync_service import ReviewSyncService
from gym_sync.tenants import Tenant

URL = os.environ.get("TEST_DATABASE_URL")
CLUB = "pg-testo-klubas"
TENANT = Tenant("pg-testas", "PostgreSQL testas", frozenset({CLUB}))
OTHER = Tenant("pg-testas-2", "Kitas PostgreSQL testas", frozenset({CLUB}))
HEADER = "club_id,review_id,rating,published_at,text\n"


def lines(*rows):
    return (HEADER + "".join(r + "\n" for r in rows)).splitlines(keepends=True)


@unittest.skipUnless(URL, "nenustatytas TEST_DATABASE_URL")
class PostgresSyncTest(unittest.TestCase):
    def setUp(self):
        self.storage = PostgresStorage(URL)
        self.storage.create_schema()
        with psycopg.connect(URL, autocommit=True) as connection:
            for table in ("reviews", "collection_reports", "tenant_settings"):
                connection.execute(f"DELETE FROM {table} WHERE tenant_id LIKE 'pg-testas%'")

    def sync(self, tenant, csv, reports=None, settings=TenantSettings()):
        with self.storage.session() as session:
            service = ReviewSyncService(tenant, session.reviews(tenant.tenant_id), settings)
            return service.sync(csv, reports or {})

    def reviews(self, tenant):
        with self.storage.session() as session:
            return session.reviews(tenant.tenant_id).list_by_club(CLUB)

    def test_repeated_import_keeps_unique_reviews_and_full_text(self):
        self.sync(TENANT, lines(f"{CLUB},r1,5,2026-10-01,Pilnas tekstas", f"{CLUB},r2,4,2026-10-02,Kitas"))
        result = self.sync(TENANT, lines(f"{CLUB},r1,5,2026-10-01,Pilnas … More"),
                           {CLUB: CollectionReport(displayed_review_count=2)})

        self.assertEqual([(r.review_id, r.text) for r in self.reviews(TENANT)],
                         [("r2", "Kitas"), ("r1", "Pilnas tekstas")])
        self.assertEqual(result.coverage[0].status, CoverageStatus.COMPLETE)

    def test_invalid_file_rolls_back_whole_import(self):
        self.sync(TENANT, lines(f"{CLUB},r1,5,2026-10-01,Gerai"))
        with self.assertRaises(ImportValidationError):
            self.sync(TENANT, lines(f"{CLUB},r2,5,2026-10-01,Gerai", f"{CLUB},r3,6,2026-10-01,Blogai"))

        self.assertEqual([r.review_id for r in self.reviews(TENANT)], ["r1"])

    def test_same_club_id_in_other_tenant_is_separate(self):
        self.sync(TENANT, lines(f"{CLUB},r1,5,2026-10-01,Gerai"))

        self.assertEqual(self.reviews(OTHER), [])

    def test_settings_are_stored_per_tenant(self):
        with self.storage.session() as session:
            session.settings.save(TENANT.tenant_id, TenantSettings(3))
            self.assertEqual(session.settings.get(TENANT.tenant_id), TenantSettings(3))
            self.assertEqual(session.settings.get(OTHER.tenant_id), TenantSettings(0))


if __name__ == "__main__":
    unittest.main()
