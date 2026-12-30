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
authentication, request-body size enforcement or rate limiting;
do not expose it publicly or submit real customer data.

## Optional database-backed demo

The API remains stateless unless `SUPPORT_DATABASE_URL` is set before starting
Uvicorn. Use a dedicated, disposable demo database only. Startup creates the
classification table if needed; this is not a migrations system.

For a local SQLite demo, set the environment variable in PowerShell:

```powershell
$env:SUPPORT_DATABASE_URL = "sqlite:///./support-demo.sqlite"
python -m uvicorn support_automation.api:app --host 127.0.0.1 --port 8000
```

For PostgreSQL, create a separate demo database and set the environment
variable to its SQLAlchemy URL (`postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME`).
Supply your own credentials locally; never commit them. In bash use
`export SUPPORT_DATABASE_URL=...` instead of the PowerShell assignment.

POST the same synthetic ticket as before, then use Swagger UI or
`GET /tickets/classification?ticket_id=T-100` to retrieve the stored routing
result, even after a server restart. Only the ID and classification fields
are persisted, not the message body. Reusing an existing ID returns 409;
unknown IDs return 404; unavailable storage returns 503.
Without a database URL, POST remains stateless and retrieval returns 503.

Run all API tests as above (the new persistence tests default to temporary
SQLite files). To exercise the same persistence tests on a **disposable**
PostgreSQL test database, set `SUPPORT_TEST_DATABASE_URL` to its URL and run:

```sh
python -m unittest discover -s support_automation/tests -p test_persistence_api.py -v
```

The tests insert synthetic records and do not clean up PostgreSQL records.
Never point them at a production database. Live PostgreSQL verification is
pending; SQLite integration is tested. Do not publish or expose the API.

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
- FastAPI exposes the same deterministic router and optional SQLAlchemy
  persistence. Live PostgreSQL verification, n8n and LLM integration remain pending.

The initial implementation, API extension and tests were AI-assisted. Review and independent
contributions should be attributed as they occur.
