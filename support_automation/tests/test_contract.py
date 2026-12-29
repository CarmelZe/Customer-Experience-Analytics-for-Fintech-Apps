"""Regression checks for the JSON contract consumed by future API clients."""
import json
import unittest

from support_automation.triage import triage


class ContractTests(unittest.TestCase):
    def test_serialized_response_contract(self):
        result = triage({"ticket_id": " T-42 ", "message": "Refund requested"})
        self.assertEqual(json.loads(json.dumps(result.to_dict())), {
            "ticket_id": "T-42",
            "category": "payment",
            "priority": "normal",
            "queue": "payments",
            "requires_human_review": False,
            "reason": "One category matched: payment.",
        })

    def test_security_overrides_multiple_categories(self):
        result = triage({"ticket_id": "T-43", "message": "Hacked login after transfer"})
        self.assertEqual((result.category, result.priority, result.queue),
                         ("security", "high", "human_review"))
        self.assertIs(result.requires_human_review, True)

    def test_repeat_delivery_is_deterministic(self):
        payload = {"ticket_id": "T-44", "message": "Please help"}
        original = payload.copy()
        self.assertEqual(triage(payload).to_dict(), triage(payload).to_dict())
        self.assertEqual(payload, original)
