# Email-to-Order Agent

An AI agent that reads customer order emails, extracts the order,
matches products against a catalogue, and routes uncertain orders
to human review.

Status: work in progress.
## Setup

1. Copy `.env.example` to `.env` and fill in the values.
2. Start the database: `docker compose up -d`
3. Create a virtual environment and install dependencies:
   `cd backend`, `python -m venv .venv`, activate it, `pip install -r requirements.txt`
4. Create the tables: `alembic upgrade head`
5. Load demo data: `python -m app.db.seed`
6. Ingest the sample emails: `python -m app.ingestion.service`
7. Try the extractor on the stored emails (needs `GEMINI_API_KEY` in `.env`):
   `python -m app.extraction.demo`

8. Run the whole pipeline (ingest, extract, match, save orders):
   `python -m app.pipeline.run`
   Safe to run repeatedly. Emails that failed because of a temporary
   error stay pending and are retried on the next run.

## How product matching works

For each product the customer asks for:

1. **Retrieve**: PostgreSQL `pg_trgm` (`word_similarity`) ranks catalogue
   products that resemble the text (minimum score 0.5, top 5).
2. **Verify**: every number in the customer's text (sizes, part numbers)
   must appear in the product name. This removes look-alikes such as a
   6205 bearing for a 6204 request, which text similarity cannot tell apart.
3. **Resolve**: one survivor is `matched`; several nearly tied are
   `ambiguous`; none is `not_found`. Each result carries a reason for the
   human reviewer.

Try it: `python -m app.matching.demo`

## Tests

Start the throwaway test database, then run pytest:

    docker compose --profile test up -d db_test
    cd backend
    pytest

The tests build their own database from the Alembic migrations.

## Evaluation

`python -m evals.runner` sends 28 realistic emails through the real
pipeline (real Gemini extraction, real database, rolled back afterwards)
and compares the result with expected outcomes written in advance.
Requests are paced to respect the free-tier rate limit.

The first 16 cases are everyday situations: clear orders, missing or past
dates, vague quantities, look-alike part numbers, unknown products and
senders, newsletters, a quoted old order and a prompt-injection attempt.
Twelve harder cases came later: quantities in words, "1,000", typos,
compact sizes ("M8x50"), conflicting or relative dates, a cancellation,
an out-of-office reply, and a fake closing tag in the email.

### What the evaluation found

First run of the harder cases: 23 of 28 correct, 2 not run (rate limit),
3 real failures:

| Problem | Cause | Fix |
|---|---|---|
| "3 boxes" of a product sold per piece became a draft | Nothing compared the customer's unit with the catalogue | Deterministic unit check, with tests |
| A stated past date was moved into next year | Prompt rule for missing years was applied too eagerly | Rule rewritten: copy full dates, never move them |
| "Within two weeks" was turned into a date | The model computed it | Rule added: relative dates are left empty for a human |

After the fixes: 28 of 28 cases fully correct, with every check at 100%,
including `never_approved`. [Add: "Three consecutive runs gave the same
result." only if that is true.]

Limits: the cases were written by the author, and the fixes were made
after seeing these exact failures, so this is a regression suite, not an
unbiased accuracy estimate for real customer mail. The model is not
perfectly repeatable, so every figure is one sample.