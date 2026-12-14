"""Kliento nustatymas complete_tolerance keičia tik to kliento aprėpties sprendimą."""

import unittest

from gym_sync.domain import CollectionReport, CoverageStatus, classify_coverage
from gym_sync.repository import SqliteReviewRepository, open_database
from gym_sync.settings import TenantSettings
from gym_sync.sync_service import ReviewSyncService
from gym_sync.tenants import Tenant

GYM_CLUB = "gym-vilnius-mokslininku-g-6a"
LEMON_CLUB = "lemon-gym-vilnius-ozo-g-25"
HEADER = "club_id,review_id,rating,published_at,text\n"


def two_reviews(club):
    return (HEADER + f"{club},r1,5,2026-10-01,Gerai\n{club},r2,4,2026-10-02,Neblogai\n").splitlines(keepends=True)


class ToleranceRuleTest(unittest.TestCase):
    def test_default_tolerance_keeps_stage_one_rule(self):
        self.assertEqual(classify_coverage(GYM_CLUB, 2, 0, CollectionReport(3)).status, CoverageStatus.PARTIAL)

    def test_missing_within_tolerance_is_complete_but_missing_is_still_reported(self):
        coverage = classify_coverage(GYM_CLUB, 2, 0, CollectionReport(3), tolerance=1)

        self.assertEqual((coverage.status, coverage.missing), (CoverageStatus.COMPLETE, 1))

    def test_missing_above_tolerance_stays_partial(self):
        self.assertEqual(classify_coverage(GYM_CLUB, 1, 0, CollectionReport(3), tolerance=1).status,
                         CoverageStatus.PARTIAL)

    def test_tolerance_does_not_hide_shortened_text_or_unknown_count(self):
        self.assertEqual(classify_coverage(GYM_CLUB, 3, 1, CollectionReport(3), tolerance=5).status,
                         CoverageStatus.PARTIAL)
        self.assertEqual(classify_coverage(GYM_CLUB, 3, 0, CollectionReport(), tolerance=5).status,
                         CoverageStatus.UNVERIFIED)

    def test_invalid_tolerance_is_rejected(self):
        for value in (-1, 1001, "1", True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                TenantSettings(value)


class SettingAffectsOnlyOwnTenantTest(unittest.TestCase):
    def setUp(self):
        self.db = open_database(":memory:")

    def tearDown(self):
        self.db.close()

    def sync(self, tenant, club, settings):
        service = ReviewSyncService(tenant, SqliteReviewRepository(self.db, tenant.tenant_id), settings)
        return service.sync(two_reviews(club), {club: CollectionReport(displayed_review_count=3)}).coverage[0]

    def test_same_data_gives_different_status_only_for_tenant_with_tolerance(self):
        gym = Tenant("gym-plius", "Gym+", frozenset({GYM_CLUB}))
        lemon = Tenant("lemon-gym", "Lemon Gym", frozenset({LEMON_CLUB}))

        gym_coverage = self.sync(gym, GYM_CLUB, TenantSettings(complete_tolerance=1))
        lemon_coverage = self.sync(lemon, LEMON_CLUB, TenantSettings())

        self.assertEqual(gym_coverage.status, CoverageStatus.COMPLETE)
        self.assertEqual(lemon_coverage.status, CoverageStatus.PARTIAL)


if __name__ == "__main__":
    unittest.main()
