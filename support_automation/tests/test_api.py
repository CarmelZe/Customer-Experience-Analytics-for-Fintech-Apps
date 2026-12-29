import unittest

from fastapi.testclient import TestClient

from support_automation.api import app
from support_automation.triage import triage


class APITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_matches_shared_router(self):
        for message in (
            "Refund requested", "Cannot log in", "Unauthorized payment",
            "Cannot log in to check a refund", "Please help",
        ):
            with self.subTest(message=message):
                payload = {"ticket_id": " T-1 ", "message": message}
                response = self.client.post("/tickets/triage", json=payload)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), triage(payload).to_dict())

    def test_invalid_fields_are_rejected_without_echo(self):
        for payload in (
            None, [], {}, {"ticket_id": "T-1", "message": 42},
            {"ticket_id": 42, "message": "Login"},
            {"ticket_id": " ", "message": "Login"},
            {"ticket_id": "T-1", "message": " "},
            {"ticket_id": "x" * 101, "message": "Login"},
            {"ticket_id": "T-1", "message": "x" * 4001},
            {"ticket_id": "T-1", "message": "Login", "extra": "SYNTHETIC-PRIVATE"},
        ):
            with self.subTest(payload_type=type(payload).__name__):
                response = self.client.post("/tickets/triage", json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json(), {"detail": "Invalid ticket payload."})

    def test_malformed_json(self):
        response = self.client.post(
            "/tickets/triage",
            content='{"message":"SYNTHETIC-PRIVATE"',
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "Invalid ticket payload."})

    def test_valid_length_boundaries(self):
        response = self.client.post(
            "/tickets/triage", json={"ticket_id": "x" * 100, "message": "x" * 4000},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["requires_human_review"])

    def test_response_does_not_echo_message(self):
        response = self.client.post(
            "/tickets/triage",
            json={"ticket_id": "T-2", "message": "Password SYNTHETIC-PRIVATE"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("SYNTHETIC-PRIVATE", response.text)

    def test_docs_and_schema(self):
        self.assertEqual(self.client.get("/docs").status_code, 200)
        response = self.client.get("/openapi.json")
        self.assertEqual(response.status_code, 200)
        schema = response.json()
        self.assertIn("get", schema["paths"]["/health"])
        self.assertIn("post", schema["paths"]["/tickets/triage"])
        self.assertEqual(
            schema["components"]["schemas"]["TicketRequest"]["additionalProperties"],
            False,
        )
        self.assertIn("422", schema["paths"]["/tickets/triage"]["post"]["responses"])


if __name__ == "__main__":
    unittest.main()
