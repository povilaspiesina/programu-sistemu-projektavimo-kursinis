"""SaaS kriterijai per HTTP API: prisijungimas, rolės, klientų izoliacija, kliento nustatymas ir būsenos nebuvimas."""

import unittest

from tests.api_support import GYM_CLUB, LEMON_CLUB, client_for, create_storage, csv_text, login, row


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.storage = create_storage()
        self.addCleanup(self.storage.close)
        self.client = client_for(self.storage)
        self.gym_manager = login(self.client, "gym-vadovas")
        self.gym_analyst = login(self.client, "gym-analitikas")
        self.lemon_manager = login(self.client, "lemon-vadovas")

    def sync(self, headers, club, displayed=None, rows=None):
        rows = rows or [row(club, "r1"), row(club, "r2", rating=4)]
        body = {"csv": csv_text(*rows), "reports": {club: {"displayed_review_count": displayed}}}
        return self.client.post("/api/sync", json=body, headers=headers)

    def coverage_of(self, headers, club):
        clubs = self.client.get("/api/coverage", headers=headers).json()["clubs"]
        return next(item for item in clubs if item["club_id"] == club)


class LoginTest(ApiTestCase):
    def test_wrong_password_is_rejected(self):
        response = self.client.post("/api/login", json={"username": "gym-vadovas", "password": "blogas"})

        self.assertEqual(response.status_code, 401)

    def test_request_without_token_is_rejected(self):
        self.assertEqual(self.client.get("/api/coverage").status_code, 401)

    def test_forged_token_is_rejected(self):
        response = self.client.get("/api/coverage", headers={"Authorization": "Bearer netikras.zetonas.x"})

        self.assertEqual(response.status_code, 401)

    def test_me_returns_tenant_and_role_from_token(self):
        body = self.client.get("/api/me", headers=self.gym_analyst).json()

        self.assertEqual((body["tenant"]["id"], body["role"]), ("gym-plius", "analyst"))


class RoleTest(ApiTestCase):
    def test_manager_can_sync(self):
        response = self.sync(self.gym_manager, GYM_CLUB, displayed=2)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["coverage"][0]["status"], "complete")

    def test_analyst_cannot_sync_and_nothing_is_written(self):
        response = self.sync(self.gym_analyst, GYM_CLUB, displayed=2)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.coverage_of(self.gym_manager, GYM_CLUB)["stored"], 0)

    def test_analyst_has_no_access_to_settings(self):
        self.assertEqual(self.client.get("/api/settings", headers=self.gym_analyst).status_code, 403)
        response = self.client.put("/api/settings", json={"complete_tolerance": 5}, headers=self.gym_analyst)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/api/coverage", headers=self.gym_analyst).status_code, 200)


class TenantIsolationTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.sync(self.gym_manager, GYM_CLUB, displayed=2)

    def test_other_tenant_cannot_read_club_by_changing_id_in_url(self):
        response = self.client.get(f"/api/clubs/{GYM_CLUB}/reviews", headers=self.lemon_manager)

        self.assertEqual(response.status_code, 403)

    def test_other_tenant_cannot_overwrite_reviews_and_archive_is_unchanged(self):
        response = self.sync(self.lemon_manager, GYM_CLUB, rows=[row(GYM_CLUB, "r1", rating=1, text="Perrašyta")])

        self.assertEqual(response.status_code, 422)
        reviews = self.client.get(f"/api/clubs/{GYM_CLUB}/reviews", headers=self.gym_manager).json()["reviews"]
        self.assertEqual([(item["review_id"], item["rating"]) for item in reviews], [("r1", 5), ("r2", 4)])

    def test_other_tenant_cannot_change_collection_report(self):
        body = {"csv": csv_text(), "reports": {GYM_CLUB: {"displayed_review_count": 0, "last_error": "x"}}}
        response = self.client.post("/api/sync", json=body, headers=self.lemon_manager)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.coverage_of(self.gym_manager, GYM_CLUB)["status"], "complete")

    def test_coverage_lists_only_own_clubs(self):
        clubs = self.client.get("/api/coverage", headers=self.lemon_manager).json()["clubs"]

        self.assertEqual([item["club_id"] for item in clubs], [LEMON_CLUB])


class TenantSettingTest(ApiTestCase):
    def test_tolerance_changes_only_own_tenant_result(self):
        self.sync(self.gym_manager, GYM_CLUB, displayed=3)
        self.sync(self.lemon_manager, LEMON_CLUB, displayed=3)
        before = (self.coverage_of(self.gym_manager, GYM_CLUB)["status"],
                  self.coverage_of(self.lemon_manager, LEMON_CLUB)["status"])

        response = self.client.put("/api/settings", json={"complete_tolerance": 1}, headers=self.gym_manager)

        after = (self.coverage_of(self.gym_manager, GYM_CLUB)["status"],
                 self.coverage_of(self.lemon_manager, LEMON_CLUB)["status"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(before, ("partial", "partial"))
        self.assertEqual(after, ("complete", "partial"))
        self.assertEqual(self.client.get("/api/settings", headers=self.lemon_manager).json(), {"complete_tolerance": 0})

    def test_negative_tolerance_is_rejected(self):
        response = self.client.put("/api/settings", json={"complete_tolerance": -1}, headers=self.gym_manager)

        self.assertEqual(response.status_code, 422)


class StatelessApiTest(ApiTestCase):
    def test_new_api_process_serves_request_with_token_from_previous_process(self):
        self.sync(self.gym_manager, GYM_CLUB, displayed=2)
        another_process = client_for(self.storage)  # nauja programos instancija be ankstesnių užklausų atminties

        response = another_process.get("/api/coverage", headers=self.gym_manager)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.coverage_of(self.gym_manager, GYM_CLUB)["stored"], 2)


class ImportErrorTest(ApiTestCase):
    def test_invalid_rating_returns_line_number_and_writes_nothing(self):
        response = self.sync(self.gym_manager, GYM_CLUB, rows=[row(GYM_CLUB, "r1"), row(GYM_CLUB, "r2", rating=6)])

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["line"], 3)
        self.assertEqual(self.coverage_of(self.gym_manager, GYM_CLUB)["stored"], 0)


if __name__ == "__main__":
    unittest.main()
