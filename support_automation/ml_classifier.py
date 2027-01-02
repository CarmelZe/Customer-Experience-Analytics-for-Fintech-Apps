"""Small, local supervised text classifier for synthetic ticket demonstrations.

Multinomial naive Bayes with Laplace smoothing and a conservative abstention
policy. Scores are model-relative probabilities, not calibrated confidence.
"""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from .triage import triage, validate_ticket

LABELS = ("security", "payment", "account_access", "unclassified")
DATA_DIR = Path(__file__).with_name("ml_data")
MIN_SCORE = 0.65
MIN_TERMS = 2


def tokenize(message):
    return re.findall(r"[a-z]+", message.lower())


def read_examples(path):
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records:
        raise ValueError("Expected nonempty labeled examples.")
    seen = set()
    for record in records:
        if (not isinstance(record, dict) or set(record) != {"message", "category"}
                or record["category"] not in LABELS
                or not isinstance(record["message"], str) or not tokenize(record["message"])):
            raise ValueError("Invalid labeled example.")
        key = " ".join(tokenize(record["message"]))
        if key in seen:
            raise ValueError("Duplicate labeled message.")
        seen.add(key)
    return records


@dataclass(frozen=True)
class Prediction:
    category: str | None
    score: float | None
    known_terms: int

    @property
    def accepted(self):
        return self.score is not None and self.score >= MIN_SCORE and self.known_terms >= MIN_TERMS


class TicketModel:
    def __init__(self, records):
        self.documents = Counter()
        self.counts = {label: Counter() for label in LABELS}
        for record in records:
            label = record["category"]
            self.documents[label] += 1
            self.counts[label].update(tokenize(record["message"]))
        if any(not self.documents[label] for label in LABELS):
            raise ValueError("Training data must include every category.")
        self.vocabulary = set().union(*(counts.keys() for counts in self.counts.values()))
        self.totals = {label: sum(counts.values()) for label, counts in self.counts.items()}

    def predict(self, message):
        words = Counter(word for word in tokenize(message) if word in self.vocabulary)
        if not words:
            return Prediction(None, None, 0)
        logs = {}
        for label in LABELS:
            prior = self.documents[label] / sum(self.documents.values())
            denominator = self.totals[label] + len(self.vocabulary)
            logs[label] = math.log(prior) + sum(
                count * math.log((self.counts[label][word] + 1) / denominator)
                for word, count in words.items()
            )
        top = max(LABELS, key=logs.get)
        score = 1 / sum(math.exp(value - logs[top]) for value in logs.values())
        return Prediction(top, score, len(words))


@lru_cache(maxsize=1)
def load_model():
    return TicketModel(read_examples(DATA_DIR / "train.json"))


def advise(payload, model=None):
    ticket = validate_ticket(payload)
    baseline = triage(payload)
    prediction = (model if model is not None else load_model()).predict(ticket.message)
    # Never change the baseline router or its persisted results. Security rules
    # and ambiguous multi-category cases cannot be overridden by the model.
    suggested = baseline.category
    if baseline.category == "security":
        reason = "Security rule takes precedence."
    elif baseline.reason == "Multiple categories matched.":
        reason = "Conflicting rules require manual assessment."
    elif baseline.category != "unclassified":
        reason = "Existing rule retained; model is advisory."
    elif prediction.accepted:
        suggested = prediction.category
        reason = "Model suggestion only; manual assessment required."
    else:
        reason = "Insufficient model evidence; manual assessment required."
    return {
        "baseline": baseline.to_dict(),
        "model_category": prediction.category,
        "model_score": prediction.score,
        "known_terms": prediction.known_terms,
        "suggested_category": suggested,
        "requires_human_review": True,
        "reason": reason,
    }


def evaluate():
    train = read_examples(DATA_DIR / "train.json")
    holdout = read_examples(DATA_DIR / "holdout.json")
    train_keys = {" ".join(tokenize(row["message"])) for row in train}
    if any(" ".join(tokenize(row["message"])) in train_keys for row in holdout):
        raise ValueError("Training and holdout messages overlap.")
    model = TicketModel(train)
    correct = accepted = accepted_correct = 0
    categories = {label: {"total": 0, "correct": 0} for label in LABELS}
    for record in holdout:
        prediction = model.predict(record["message"])
        label = record["category"]
        match = prediction.category == label
        correct += match
        accepted += prediction.accepted
        accepted_correct += prediction.accepted and match
        categories[label]["total"] += 1
        categories[label]["correct"] += match
    return {"train_examples": len(train), "holdout_examples": len(holdout),
            "raw_correct": correct, "accepted": accepted,
            "accepted_correct": accepted_correct, "abstained": len(holdout) - accepted,
            "per_category": categories}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
