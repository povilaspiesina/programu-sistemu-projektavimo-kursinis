"""Pagrindinio modulio testai pagal I etapo scenarijus. Duomenų bazė laikoma tik atmintyje."""

import unittest

from gym_sync.domain import (AccessDeniedError, CollectionReport, CoverageStatus, ImportValidationError,
                             classify_coverage)
from gym_sync.repository import SqliteReviewRepository, open_database
from gym_sync.sync_service import ReviewSyncService
from gym_sync.tenants import Tenant

CLUB = "gym-vilnius-mokslininku-g-6a"
OTHER_CLUB = "lemon-gym-vilnius-ozo-g-25"
HEADER = "club_id,review_id,rating,published_at,text\n"
FULL_TEXT = "Puiki salė, daug treniruoklių ir malonus personalas."
GYM_PLIUS = Tenant("gym-plius", "Gym+ vadyba", frozenset({CLUB}))
LEMON_GYM = Tenant("lemon-gym", "Lemon Gym vadyba", frozenset({OTHER_CLUB}))


def csv_lines(*rows):
    return (HEADER + "".join(row + "\n" for row in rows)).splitlines(keepends=True)


def review_row(review_id, rating=5, text=FULL_TEXT, club=CLUB):
    return f'{club},{review_id},{rating},2026-10-02,"{text}"'


class SyncTestCase(unittest.TestCase):
    def setUp(self):
        self.db = open_database(":memory:")
        self.service = self.service_for(GYM_PLIUS)

    def tearDown(self):
        self.db.close()

    def service_for(self, tenant):
        return ReviewSyncService(tenant, SqliteReviewRepository(self.db, tenant.tenant_id))


class NormalScenarioTest(SyncTestCase):
    def setUp(self):
        super().setUp()
        self.service.sync(csv_lines(review_row("r1")), {})
        self.new_csv = csv_lines(review_row("r1"), review_row("r2", rating=3))
        self.maps_shows_two = {CLUB: CollectionReport(displayed_review_count=2)}

    def test_new_review_is_added_and_coverage_is_complete(self):
        result = self.service.sync(self.new_csv, self.maps_shows_two)

        coverage = result.coverage[0]
        self.assertEqual((coverage.stored, coverage.missing, coverage.status), (2, 0, CoverageStatus.COMPLETE))

    def test_repeated_import_does_not_create_duplicates(self):
        self.service.sync(self.new_csv, self.maps_shows_two)
        self.service.sync(self.new_csv, self.maps_shows_two)

        self.assertEqual(len(self.service.reviews(CLUB)), 2)


class BoundaryScenarioTest(SyncTestCase):
    def setUp(self):
        super().setUp()
        self.service.sync(csv_lines(review_row("r1")), {})

    def test_shortened_text_does_not_replace_full_text(self):
        self.service.sync(csv_lines(review_row("r1", text="Short … More")), {})

        self.assertEqual([review.text for review in self.service.reviews(CLUB)], [FULL_TEXT])

    def test_unknown_maps_count_gives_unverified_without_missing(self):
        result = self.service.sync(csv_lines(review_row("r1", text="Short … More")), {CLUB: CollectionReport()})

        coverage = result.coverage[0]
        self.assertEqual((coverage.stored, coverage.missing, coverage.status), (1, None, CoverageStatus.UNVERIFIED))


class ErrorScenarioTest(SyncTestCase):
    def test_invalid_rating_rejects_whole_csv_and_keeps_archive(self):
        self.service.sync(csv_lines(review_row("r1")), {})

        with self.assertRaises(ImportValidationError) as raised:
            self.service.sync(csv_lines(review_row("r2", rating=6)), {})

        self.assertEqual(raised.exception.line_number, 2)
        self.assertEqual([review.review_id for review in self.service.reviews(CLUB)], ["r1"])


class CoverageRulesTest(unittest.TestCase):
    def test_recorded_collection_error_gives_error_status(self):
        coverage = classify_coverage(CLUB, 2, 0, CollectionReport(2, last_error="timeout"))

        self.assertEqual(coverage.status, CoverageStatus.ERROR)

    def test_fewer_stored_than_displayed_gives_partial_with_missing_count(self):
        coverage = classify_coverage(CLUB, 1, 0, CollectionReport(3))

        self.assertEqual((coverage.status, coverage.missing), (CoverageStatus.PARTIAL, 2))

    def test_remaining_shortened_text_prevents_complete_status(self):
        coverage = classify_coverage(CLUB, 2, 1, CollectionReport(2))

        self.assertEqual(coverage.status, CoverageStatus.PARTIAL)


class TenantIsolationTest(SyncTestCase):
    def setUp(self):
        super().setUp()
        self.service.sync(csv_lines(review_row("r1")), {})
        self.lemon = self.service_for(LEMON_GYM)

    def test_tenant_cannot_read_other_tenants_club(self):
        with self.assertRaises(AccessDeniedError):
            self.lemon.reviews(CLUB)

    def test_tenant_cannot_write_into_other_tenants_club(self):
        with self.assertRaises(ImportValidationError):
            self.lemon.sync(csv_lines(review_row("r1", rating=1, text="Perrašyta")), {})

        self.assertEqual([review.text for review in self.service.reviews(CLUB)], [FULL_TEXT])

    def test_repository_only_returns_rows_of_its_own_tenant(self):
        lemon_repository = SqliteReviewRepository(self.db, LEMON_GYM.tenant_id)

        self.assertIsNone(lemon_repository.find(CLUB, "r1"))
        self.assertEqual(lemon_repository.list_by_club(CLUB), [])


if __name__ == "__main__":
    unittest.main()
