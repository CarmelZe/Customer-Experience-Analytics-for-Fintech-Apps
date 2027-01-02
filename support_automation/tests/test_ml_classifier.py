import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from support_automation.api import app
from support_automation.ml_classifier import (
    DATA_DIR, LABELS, Prediction, TicketModel, advise, evaluate, load_model,
    read_examples, tokenize,
)
from support_automation.triage import triage


class ModelTests(unittest.TestCase):
    def test_training_and_holdout_are_distinct(self):
        train = read_examples(DATA_DIR / "train.json")
        holdout = read_examples(DATA_DIR / "holdout.json")
        self.assertEqual(set(row["category"] for row in train), set(LABELS))
        self.assertTrue({tuple(tokenize(row["message"])) for row in train}.isdisjoint(
            {tuple(tokenize(row["message"])) for row in holdout}))
        report = evaluate()
        self.assertEqual(report["holdout_examples"], 16)
        self.assertEqual(report["accepted"] + report["abstained"], 16)
        self.assertGreaterEqual(report["raw_correct"], 12)

    def test_model_learns_from_labels(self):
        records = [{"message": " ".join([word] * 4), "category": category}
                   for word, category in zip(("alpha", "beta", "gamma", "delta"), LABELS)]
        model = TicketModel(records)
        self.assertEqual(model.predict("beta beta").category, "payment")
        changed = [{"message": row["message"], "category": LABELS[(index + 1) % 4]}
                   for index, row in enumerate(records)]
        self.assertEqual(TicketModel(changed).predict("beta beta").category, "account_access")

    def test_abstention(self):
        result = load_model().predict("xyzzy qqqqq")
        self.assertIsNone(result.category)
        self.assertFalse(result.accepted)
        self.assertFalse(load_model().predict("refund").accepted)

    def test_low_score_and_unknown_terms_require_review(self):
        for message in ("I need information about my account", "xyzzy qqqqq"):
            result = advise({"ticket_id": "T-0", "message": message})
            self.assertEqual(result["suggested_category"], "unclassified")
            self.assertTrue(result["requires_human_review"])

    def test_security_and_conflict_never_overridden(self):
        with patch("support_automation.ml_classifier.load_model") as model:
            model.return_value.predict.return_value = Prediction("payment", .99, 3)
            for text, expected in [("Unauthorized payment", "security"),
                                   ("Login refund", "unclassified")]:
                payload = {"ticket_id": "T-1", "message": text}
                result = advise(payload)
                self.assertEqual(result["suggested_category"], expected)
                self.assertTrue(result["requires_human_review"])
                self.assertEqual(result["baseline"], triage(payload).to_dict())

    def test_model_can_suggest_category_for_rule_miss(self):
        payload = {"ticket_id": "T-2", "message": "My reimbursement is delayed after checkout"}
        result = advise(payload)
        self.assertEqual(result["baseline"]["category"], "unclassified")
        self.assertEqual(result["suggested_category"], "payment")
        self.assertTrue(result["requires_human_review"])


class AssistAPITests(unittest.TestCase):
    def test_endpoint_is_advisory_only(self):
        with patch.dict("os.environ", {"SUPPORT_DATABASE_URL": "sqlite:///:memory:"}):
            with TestClient(app) as client:
                payload = {"ticket_id": "ML-1", "message": "Someone moved money from my wallet without consent"}
                response = client.post("/tickets/triage/assist", json=payload)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()["requires_human_review"])
                self.assertNotIn(payload["message"], response.text)
                self.assertEqual(client.get("/tickets/classification?ticket_id=ML-1").status_code, 404)
                self.assertEqual(client.post("/tickets/triage", json=payload).json(), triage(payload).to_dict())

    def test_invalid_payload(self):
        with TestClient(app) as client:
            response = client.post("/tickets/triage/assist", json={"ticket_id": "T", "message": " "})
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json(), {"detail": "Invalid ticket payload."})

if __name__ == "__main__":
    unittest.main()
