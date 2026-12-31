"""Check the exported workflow structure and API contract, not the n8n runtime."""
import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from support_automation.api import app


WORKFLOW = Path(__file__).resolve().parents[1] / "n8n" / "support-triage.json"


class WorkflowContractTests(unittest.TestCase):
    def setUp(self):
        self.workflow = json.loads(WORKFLOW.read_text(encoding="utf-8"))
        self.nodes = {node["name"]: node for node in self.workflow["nodes"]}
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_graph_is_manual_and_local_only(self):
        self.assertFalse(self.workflow["active"])
        self.assertEqual(len(self.nodes), 6)
        self.assertEqual(len({node["id"] for node in self.nodes.values()}), 6)
        self.assertEqual(self.nodes["Manual Trigger"]["type"], "n8n-nodes-base.manualTrigger")
        for source, target in [
            ("Manual Trigger", "Synthetic Ticket"),
            ("Synthetic Ticket", "Classify Ticket"),
            ("Classify Ticket", "Needs Human Review?"),
        ]:
            self.assertEqual(self.workflow["connections"][source]["main"][0][0]["node"], target)
        for node in self.nodes.values():
            self.assertNotIn("credentials", node)
        http = self.nodes["Classify Ticket"]["parameters"]
        self.assertEqual(http["method"], "POST")
        self.assertEqual(http["url"], "http://127.0.0.1:8000/tickets/triage")
        self.assertTrue(http["sendBody"])
        self.assertEqual(http["specifyBody"], "json")
        self.assertEqual(http["jsonBody"], "={{ JSON.stringify({ ticket_id: $json.ticket_id, message: $json.message }) }}")
        self.assertEqual(http["options"]["timeout"], 10000)

    def test_branch_conditions_and_api_contract(self):
        condition = self.nodes["Needs Human Review?"]["parameters"]["conditions"]["conditions"][0]
        self.assertEqual(condition["leftValue"], "={{ $json.requires_human_review }}")
        self.assertEqual(condition["operator"]["operation"], "true")
        branches = self.workflow["connections"]["Needs Human Review?"]["main"]
        self.assertEqual([branch[0]["node"] for branch in branches],
                         ["Human Review Suggestion", "Routine Queue Suggestion"])
        sample = {a["name"]: a["value"] for a in
                  self.nodes["Synthetic Ticket"]["parameters"]["assignments"]["assignments"]}
        for message, expected_review, expected_queue in [
            (sample["message"], True, "human_review"),
            ("Refund requested", False, "payments"),
            ("Please help", True, "human_review"),
        ]:
            with self.subTest(message=message):
                response = self.client.post("/tickets/triage",
                                            json={"ticket_id": "N8N-SYNTHETIC", "message": message})
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertIs(data["requires_human_review"], expected_review)
                self.assertEqual(data["queue"], expected_queue)
                target = branches[0 if expected_review else 1][0]["node"]
                config = self.nodes[target]["parameters"]
                self.assertTrue(config["includeOtherFields"])
                outcome = config["assignments"]["assignments"][0]
                self.assertEqual(outcome["name"], "workflow_outcome")
                self.assertEqual(outcome["value"], "human_review" if expected_review else "routine_queue")


if __name__ == "__main__":
    unittest.main()
