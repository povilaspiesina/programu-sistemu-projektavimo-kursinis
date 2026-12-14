"""Duomenų vientisumo bandymas (I etapo sėkmės kriterijus) per API su SQLite atmintyje, be tinklo."""

import unittest

from gym_sync.integrity_check import IntegrityScenario
from tests.api_support import PASSWORD, client_for, create_storage


def test_client_transport(client):
    def send(method, path, body, token):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = client.request(method, path, json=body, headers=headers)
        return response.status_code, response.json()
    return send


class IntegrityScenarioTest(unittest.TestCase):
    def setUp(self):
        self.storage = create_storage()
        self.addCleanup(self.storage.close)
        self.transport = test_client_transport(client_for(self.storage))

    def test_all_stage_one_criteria_are_met(self):
        checks = IntegrityScenario(self.transport, PASSWORD).run()

        failed = [f"{c.criterion}: laukta {c.expected}, gauta {c.actual}" for c in checks if not c.passed]
        self.assertEqual(failed, [])
        self.assertEqual(len(checks), 10)

    def test_scenario_can_be_repeated_with_same_result(self):
        IntegrityScenario(self.transport, PASSWORD).run()
        second = IntegrityScenario(self.transport, PASSWORD).run()

        self.assertTrue(all(check.passed for check in second))


if __name__ == "__main__":
    unittest.main()
