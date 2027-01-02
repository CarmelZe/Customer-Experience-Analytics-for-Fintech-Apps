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
Never point them at a production database. SQLite and PostgreSQL 16 integration tests passed in GitHub Actions
([CI run](https://github.com/CarmelZe/Customer-Experience-Analytics-for-Fintech-Apps/actions/runs/52714741859)). Do not publish or expose the API.

## n8n workflow demo

Import [support-triage.json](n8n/support-triage.json) into a local n8n instance
using the workflow editor's JSON import option. The workflow is inactive and
uses a manual trigger; it does not expose a webhook or contact real customers.

1. Start the FastAPI service on your machine using the local HTTP API setup above.
2. Start n8n on the same machine and import the JSON file.
3. Run the workflow manually. The default synthetic message is
   `Unauthorized payment`; the expected terminal node is Human Review Suggestion.
4. Change the message in Synthetic Ticket to `Refund requested` and run again.
   The expected terminal node is Routine Queue Suggestion with queue `payments`.
5. Inspect the last node's output for the API result and `workflow_outcome`.

The HTTP Request node posts exactly the ticket ID and synthetic message to
the local API. The ticket ID is generated from the current timestamp. The IF
node follows the API's boolean human-review flag; both branches return a
routing suggestion only, without sending notifications or performing actions.
Failed HTTP responses stop execution; no automatic retries are configured.
The demo works with the stateless API or the optional database configuration.

The default address assumes n8n and FastAPI run directly on the same host.
A containerized n8n instance has a different network namespace; configure a
private address reachable from that container if needed. Do not expose the
unauthenticated API publicly. Never submit real customer data or credentials.

Run the Python workflow contract checks with the standard test suite:
`python -m unittest discover -s support_automation/tests -p test_n8n_workflow.py -v`.
These check JSON structure, connections and the real API contract; they are
not proof that n8n has imported or executed the workflow.

For an actual end-to-end smoke test, use Docker Engine on Linux and the API
dependencies above, then run from the repository root:

```sh
python -m support_automation.n8n.smoke_test
```

The harness starts a loopback-only FastAPI server with a temporary SQLite
database, imports the exported workflow into a disposable pinned n8n container,
and executes three synthetic cases (security, refund, unclassified). It checks
the chosen terminal node, routing fields and the persisted database record.
The same command runs in GitHub Actions as a separate n8n-smoke job. The test
requires port 8000 to be free and Docker host networking on Linux; no production
credentials, external notifications or real tickets are used. The workflow
remains inactive. Only a passing n8n-smoke job confirms actual runtime execution.
See the official [n8n import guide](https://docs.n8n.io/workflows/export-import/)
and [HTTP Request node guide](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/).

## Optional local ML classification

An independent, supervised machine-learning model (multinomial naive Bayes)
learns English ticket categories from 48 hand-authored synthetic examples.
No paid provider, API key, downloaded model, or external request is needed.
The default rule-based API, persistence and n8n workflow remain unchanged.

```sh
python -m support_automation.ml_classifier
curl -X POST http://127.0.0.1:8000/tickets/triage/assist -H "Content-Type: application/json" -d '{"ticket_id":"ML-1","message":"The reimbursement for my purchase is delayed"}'
```

The report measures predictions on the separate 16-example synthetic holdout,
including abstentions and per-category raw accuracy counts. It is a
small demonstration; examples are authored in the same domain and share words
and phrasing with training data. It is not evidence of performance on real
customer traffic.
The endpoint returns the baseline, learned model label and model-relative
score (not calibrated confidence), known vocabulary count, and an advisory
category. It abstains when evidence is weak (fewer than two distinct known
terms or score below 0.65); known rule categories and conflicting rules take
precedence. Every advisory result requires manual review, irrespective of score.
The endpoint does not persist results, send messages, or route tickets.

The datasets are synthetic and intentionally limited; the model is English-only
and cannot reliably understand intent, negation or context. Do not use it
to make decisions about real accounts. An LLM-based comparison remains future work.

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
  persistence. The n8n demo consumes this API; the optional local ML advisory endpoint is separate.
  LLM integration remains pending.

The initial implementation, API extension and tests were AI-assisted. Review and independent
contributions should be attributed as they occur.
