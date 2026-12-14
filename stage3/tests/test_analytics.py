import unittest

from fastapi.testclient import TestClient

from gym_sync.analytics import summarize
from gym_sync.api import create_app
from gym_sync.auth import TokenService
from gym_sync.club_directory import ClubInfo
from gym_sync.csv_parser import ReviewCsvParser
from gym_sync.domain import Review
from gym_sync.tenants import Tenant
from tests.api_support import LEMON_CLUB, SECRET, create_storage, csv_text, login

VILNIUS = "gym-vilnius-mokslininku-g-6a"
KAUNAS = "gym-kaunas-baltu-pr-49f"
DIRECTORY = {
    VILNIUS: ClubInfo(VILNIUS, "Mokslininkų", "Mokslininkų g. 6A", "Vilnius"),
    KAUNAS: ClubInfo(KAUNAS, "Baltų", "Baltų pr. 49F", "Kaunas"),
    LEMON_CLUB: ClubInfo(LEMON_CLUB, "Ozas", "Ozo g. 25", "Vilnius"),
}
TENANTS = {
    "gym-plius": Tenant("gym-plius", "Gym+ vadyba", frozenset({VILNIUS, KAUNAS})),
    "lemon-gym": Tenant("lemon-gym", "Lemon Gym vadyba", frozenset({LEMON_CLUB})),
    "bandymai": Tenant("bandymai", "Bandymai", frozenset({"bandymo-klubas"})),
}


def review(club, review_id, rating, published_at="2026-09-01", text="", reply=""):
    return Review(club, review_id, rating, published_at, text, "Ona", reply)


class SummarizeTest(unittest.TestCase):
    def test_totals_distribution_months_and_cities(self):
        data = {VILNIUS: [review(VILNIUS, "a", 5, "2026-09-01", "Gerai", "Ačiū"), review(VILNIUS, "b", 3, "2026-08-15")],
                KAUNAS: [review(KAUNAS, "c", 1, "2026-09-20", "Blogai")]}

        result = summarize(data, DIRECTORY)

        self.assertEqual(result["totals"], {"reviews": 3, "clubs": 2, "average": 3.0,
                                            "with_text_share": 0.667, "reply_share": 0.333})
        self.assertEqual([item["count"] for item in result["ratings"]], [1, 0, 1, 0, 1])
        self.assertEqual(result["months"][-2:], [{"month": "2026-08", "count": 1, "average": 3.0},
                                                 {"month": "2026-09", "count": 2, "average": 3.0}])
        self.assertEqual(len(result["months"]), 24)
        self.assertEqual([(row["city"], row["count"]) for row in result["cities"]], [("Vilnius", 2), ("Kaunas", 1)])

    def test_empty_selection_gives_empty_summary(self):
        result = summarize({VILNIUS: []}, DIRECTORY)

        self.assertEqual(result["totals"]["reviews"], 0)
        self.assertIsNone(result["totals"]["average"])
        self.assertEqual(result["months"], [])
        self.assertEqual(result["clubs"], [])


class AnalyticsApiTest(unittest.TestCase):
    def setUp(self):
        self.storage = create_storage()
        self.addCleanup(self.storage.close)
        self.client = TestClient(create_app(self.storage, TENANTS, TokenService(SECRET), DIRECTORY))
        self.analyst = login(self.client, "gym-analitikas")
        manager = login(self.client, "gym-vadovas")
        rows = [f"{VILNIUS},v1,5,2026-09-01,Puiku,Ona,", f"{VILNIUS},v2,4,2026-08-01,,Jonas,",
                f"{KAUNAS},k1,2,2026-09-10,Šalta salė,Rūta,Ačiū"]
        self.assertEqual(self.client.post("/api/sync", json={"csv": csv_text(*rows), "reports": {}},
                                          headers=manager).status_code, 200)

    def test_analyst_sees_analytics_filtered_by_city(self):
        everything = self.client.get("/api/analytics", headers=self.analyst).json()
        kaunas = self.client.get("/api/analytics", params={"city": "Kaunas"}, headers=self.analyst).json()

        self.assertEqual(everything["totals"]["reviews"], 3)
        self.assertEqual(kaunas["totals"]["reviews"], 1)
        self.assertEqual([club["club_id"] for club in kaunas["clubs"]], [KAUNAS])

    def test_reviews_of_all_clubs_filtered_by_city_rating_and_text(self):
        def ids(**params):
            body = self.client.get("/api/reviews", params=params, headers=self.analyst).json()
            return [item["review_id"] for item in body["reviews"]]

        self.assertEqual(ids(), ["k1", "v1", "v2"])
        self.assertEqual(ids(city="Vilnius"), ["v1", "v2"])
        self.assertEqual(ids(rating=2), ["k1"])
        self.assertEqual(ids(q="šalta"), ["k1"])

    def test_filter_cannot_reach_other_tenant_club(self):
        body = self.client.get("/api/reviews", params={"club": LEMON_CLUB}, headers=self.analyst).json()

        self.assertEqual(body, {"total": 0, "reviews": []})

    def test_coverage_includes_club_name_and_city(self):
        clubs = self.client.get("/api/coverage", headers=self.analyst).json()["clubs"]

        self.assertEqual({(club["club_id"], club["city"]) for club in clubs}, {(VILNIUS, "Vilnius"), (KAUNAS, "Kaunas")})


    def test_export_reviews_csv_uses_same_filters_and_can_be_imported_again(self):
        response = self.client.get("/api/export/reviews.csv", params={"city": "Vilnius"}, headers=self.analyst)

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["content-disposition"])
        lines = response.text.splitlines()
        self.assertEqual(lines[0], "club_id,review_id,rating,published_at,text,author,owner_reply_text,club_name,city")
        self.assertEqual([line.split(",")[1] for line in lines[1:]], ["v1", "v2"])
        parsed = ReviewCsvParser({VILNIUS, KAUNAS}).parse(response.text.splitlines(keepends=True))
        self.assertEqual([item.review_id for item in parsed], ["v1", "v2"])

    def test_export_club_comparison_csv(self):
        response = self.client.get("/api/export/clubs.csv", headers=self.analyst)

        rows = response.text.splitlines()
        self.assertEqual(rows[0], "club_id,name,address,city,count,average,reply_share")
        self.assertEqual(rows[1], f"{VILNIUS},Mokslininkų,Mokslininkų g. 6A,Vilnius,2,4.5,0.0")

    def test_export_requires_login(self):
        self.assertEqual(self.client.get("/api/export/reviews.csv").status_code, 401)

if __name__ == "__main__":
    unittest.main()
