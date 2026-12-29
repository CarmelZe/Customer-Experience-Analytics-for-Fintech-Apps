# Support ticket automation — routing baseline

A standalone extension of the fintech customer-experience analytics project.
It suggests support queues for incoming tickets. It does not modify accounts,
send messages, or perform financial transactions.

## Run locally

From the repository root, using Python 3.10+ (no third-party dependencies for the CLI):

```sh
python -m support_automation support_automation/examples/payment.json
python -m support_automation support_automation/examples/security.json
python -m support_automation support_automation/examples/ambiguous.json
python -m unittest discover -s support_automation/tests -p test_triage.py -v
python -m unittest discover -s support_automation/tests -p test_contract.py -v
```

The three synthetic examples suggest the payments queue, high-priority human
review, and human review for conflicting categories, respectively.

## Local HTTP API

Install only the API dependencies in a Python 3.10+ virtual environment:

```sh
python -m venv .venv
# Activate .venv (Windows PowerShell: .venv\Scripts\Activate.ps1)
# macOS/Linux: source .venv/bin/activate
python -m pip install -r support_automation/requirements-api.txt
python -m uvicorn support_automation.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs in a browser for interactive API documentation.
From another terminal, try:

```sh
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/tickets/triage -H "Content-Type: application/json" -d '{"ticket_id":"T-100","message":"Refund requested"}'
```

On Windows PowerShell, use `curl.exe` or the Swagger UI instead of the shell
example. The POST returns the same routing suggestion as the CLI, with HTTP
200 for valid input and 422 for invalid input (a fixed error message without
the submitted text).

Run all support automation tests after installing the API dependencies:

```sh
python -m unittest discover -s support_automation/tests -v
```

To run only the dependency-free baseline tests, use
`python -m unittest discover -s support_automation/tests -p test_triage.py -v`
and repeat with `-p test_contract.py`.

This API is a local, synthetic-data demo, not a production service. It has no
authentication, request-body size enforcement, persistence or rate limiting;
do not expose it publicly or submit real customer data.

## JSON contract

Input: exactly two non-blank string fields, `ticket_id` (up to 100 characters)
and `message` (up to 4000 characters). Whitespace is trimmed. Invalid JSON or
invalid fields cause the CLI to exit with status 2.

Output: ticket ID, category, priority, suggested queue, human-review flag,
and a short explanation. The message body is not echoed.

## Design and limits

- Keyword rules are deterministic and intentionally simple. Security matches
  take precedence; ambiguous or unmatched tickets go to human review.
- This is an English-language baseline, not an AI classifier. It does not
  understand negation, paraphrases or multilingual text. Even a matched
  category can be wrong; do not use it for unsupervised production decisions.
- Only synthetic examples are included. Do not use real account numbers,
  credentials, customer messages or other private data in examples or commits.
- FastAPI exposes the same deterministic router. n8n, database and LLM
  integration are separate future milestones, not implemented features.

The initial implementation, API extension and tests were AI-assisted. Review and independent
contributions should be attributed as they occur.
