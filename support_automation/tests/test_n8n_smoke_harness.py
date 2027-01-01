"""Regression tests for the n8n smoke-check harness (no Docker required)."""
import json
import unittest

from support_automation.n8n.smoke_test import (
    WORKFLOW, extract_execution, make_case, validate_execution,
)


class SmokeHarnessTests(unittest.TestCase):
    def test_case_changes_only_synthetic_sample_and_metadata(self):
        original = json.loads(WORKFLOW.read_text(encoding="utf-8"))
        sample = make_case(original, "payment", "Refund requested")
        self.assertEqual(sample["connections"], original["connections"])
        self.assertFalse(sample["active"])
        self.assertNotEqual(sample["nodes"][1], original["nodes"][1])
        self.assertEqual(sample["nodes"][2:], original["nodes"][2:])
        self.assertEqual(original["nodes"][1]["parameters"]["assignments"]["assignments"][1]["value"],
                         "Unauthorized payment")

    def execution(self, target="Routine Queue Suggestion", other=None):
        payload = {"ticket_id": "N8N-123", "category": "payment",
                   "requires_human_review": False, "queue": "payments",
                   "workflow_outcome": "routine_queue"}
        runs = {target: [{"data": {"main": [[{"json": payload}]]}}]}
        if other:
            runs[other] = []
        return {"data": {"resultData": {"lastNodeExecuted": target, "runData": runs}}}

    def test_extract_and_validate(self):
        result = extract_execution("startup log\n" + json.dumps(self.execution(), indent=2))
        self.assertEqual(validate_execution(result, False, "payments", "payment")["ticket_id"], "N8N-123")

    def test_wrong_branch_or_output_fails(self):
        for value in (self.execution("Human Review Suggestion"),
                      self.execution(other="Human Review Suggestion")):
            with self.assertRaises(ValueError):
                validate_execution(value, False, "payments", "payment")
        with self.assertRaises(ValueError):
            validate_execution(self.execution(), False, "account_support", "payment")
        with self.assertRaises(ValueError):
            extract_execution("no execution JSON")


if __name__ == "__main__":
    unittest.main()
