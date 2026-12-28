"""Validate and route synthetic fintech support tickets.

The deterministic rules are an explainable baseline, not an AI model.
The result is a suggested queue, never a financial or account action.
"""

import re
from dataclasses import dataclass, asdict


class TicketValidationError(ValueError):
    """An input ticket does not match the documented JSON contract."""


@dataclass(frozen=True)
class Ticket:
    ticket_id: str
    message: str


@dataclass(frozen=True)
class TriageResult:
    ticket_id: str
    category: str
    priority: str
    queue: str
    requires_human_review: bool
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


RULES = {
    "security": ("fraud", "unauthorized", "stolen", "hacked", "suspicious transaction"),
    "payment": ("payment", "transfer", "charged", "refund", "transaction"),
    "account_access": ("login", "log in", "password", "locked out", "sign in"),
}
QUEUES = {"payment": "payments", "account_access": "account_support"}


def validate_ticket(payload: object) -> Ticket:
    """Accept only a small JSON object with non-blank, bounded strings."""
    if not isinstance(payload, dict):
        raise TicketValidationError("Ticket must be a JSON object.")
    if set(payload) != {"ticket_id", "message"}:
        raise TicketValidationError("Expected only ticket_id and message.")
    values = {}
    for name, limit in (("ticket_id", 100), ("message", 4000)):
        value = payload[name]
        if not isinstance(value, str) or not value.strip():
            raise TicketValidationError(f"{name} must be a non-blank string.")
        if len(value) > limit:
            raise TicketValidationError(f"{name} must be at most {limit} characters.")
        values[name] = value.strip()
    return Ticket(**values)


def _matches(message: str, phrase: str) -> bool:
    # Word boundaries prevent "fraudulent" from matching "fraud" by accident.
    pattern = r"(?<!\w)" + r"\s+".join(re.escape(part) for part in phrase.split()) + r"(?!\w)"
    return bool(re.search(pattern, message, flags=re.IGNORECASE))


def triage(payload: object) -> TriageResult:
    """Return an explainable routing suggestion for a validated ticket."""
    ticket = validate_ticket(payload)
    matches = [
        category for category, terms in RULES.items()
        if any(_matches(ticket.message, term) for term in terms)
    ]
    if "security" in matches:
        return TriageResult(ticket.ticket_id, "security", "high", "human_review", True,
                            "Security-related wording requires manual assessment.")
    if len(matches) != 1:
        reason = "Multiple categories matched." if matches else "No category matched."
        return TriageResult(ticket.ticket_id, "unclassified", "normal",
                            "human_review", True, reason)
    category = matches[0]
    return TriageResult(ticket.ticket_id, category, "normal", QUEUES[category], False,
                        f"One category matched: {category}.")
