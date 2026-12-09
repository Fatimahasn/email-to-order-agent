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