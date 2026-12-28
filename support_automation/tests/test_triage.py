import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support_automation.triage import TicketValidationError, triage, validate_ticket


def ticket(message):
    return {"ticket_id": "T-001", "message": message}


class ValidationTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(validate_ticket({"ticket_id": " T-1 ", "message": " Hello "}).ticket_id, "T-1")

    def test_invalid_payloads(self):
        for payload in (None, [], {}, ticket(" "), ticket(12),
                        {"ticket_id": "", "message": "Hello"},
                        {"ticket_id": "T-1", "message": "Hello", "extra": "x"}):
            with self.subTest(payload=payload):
                with self.assertRaises(TicketValidationError):
                    triage(payload)

    def test_max_lengths(self):
        validate_ticket({"ticket_id": "x" * 100, "message": "x" * 4000})
        for payload in ({"ticket_id": "x" * 101, "message": "x"}, ticket("x" * 4001)):
            with self.assertRaises(TicketValidationError):
                triage(payload)


class RoutingTests(unittest.TestCase):
    def test_payment(self):
        result = triage(ticket("My TRANSFER is pending."))
        self.assertEqual((result.category, result.queue, result.requires_human_review),
                         ("payment", "payments", False))

    def test_account_access(self):
        result = triage(ticket("I cannot log   in."))
        self.assertEqual(result.queue, "account_support")

    def test_security_overrides_payment(self):
        result = triage(ticket("Unauthorized payment"))
        self.assertEqual((result.category, result.priority, result.queue, result.requires_human_review),
                         ("security", "high", "human_review", True))

    def test_no_match(self):
        self.assertTrue(triage(ticket("Please help me.")).requires_human_review)

    def test_ambiguous(self):
        result = triage(ticket("I cannot log in to check my refund."))
        self.assertEqual((result.category, result.queue), ("unclassified", "human_review"))

    def test_word_boundaries(self):
        self.assertTrue(triage(ticket("The repayment schedule is unclear.")).requires_human_review)

    def test_result_does_not_echo_message(self):
        result = triage(ticket("My password is EXAMPLE-DO-NOT-USE")).to_dict()
        self.assertNotIn("EXAMPLE-DO-NOT-USE", json.dumps(result))

    def test_cli_example(self):
        result = subprocess.run([sys.executable, "-m", "support_automation",
                                 "support_automation/examples/payment.json"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["queue"], "payments")

    def test_cli_invalid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("not JSON", encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "support_automation", str(path)],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("not JSON", result.stderr)


if __name__ == "__main__":
    unittest.main()
