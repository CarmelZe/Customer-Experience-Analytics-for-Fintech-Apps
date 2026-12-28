"""Run triage against a local JSON file, without credentials or services."""

import argparse
import json
import sys
from pathlib import Path

from .triage import TicketValidationError, triage


def main() -> int:
    parser = argparse.ArgumentParser(description="Suggest a queue for a support ticket.")
    parser.add_argument("ticket", type=Path, help="Path to a JSON ticket file")
    args = parser.parse_args()
    try:
        payload = json.loads(args.ticket.read_text(encoding="utf-8"))
        result = triage(payload)
    except (OSError, UnicodeError, json.JSONDecodeError, TicketValidationError):
        # Avoid printing raw ticket contents or filesystem details on failure.
        print("Invalid or unreadable ticket JSON; check the documented contract.", file=sys.stderr)
        return 2
    print(json.dumps(result.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
