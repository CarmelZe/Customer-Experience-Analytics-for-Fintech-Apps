# Support ticket automation — routing baseline

A standalone extension of the fintech customer-experience analytics project.
It suggests support queues for incoming tickets. It does not modify accounts,
send messages, or perform financial transactions.

## Run locally

From the repository root, using Python 3.10+ (no third-party dependencies for this component):

```sh
python -m support_automation support_automation/examples/payment.json
python -m support_automation support_automation/examples/security.json
python -m support_automation support_automation/examples/ambiguous.json
python -m unittest discover -s support_automation/tests -v
```

The three synthetic examples suggest the payments queue, high-priority human
review, and human review for conflicting categories, respectively.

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
- No FastAPI, n8n, database or LLM hookup yet. Those are separate future
  milestones, not implemented features.

Initial implementation and tests were AI-assisted. Review and independent
contributions should be attributed as they occur.
