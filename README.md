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

## Tests

Start the throwaway test database, then run pytest:

    docker compose --profile test up -d db_test
    cd backend
    pytest

The tests build their own database from the Alembic migrations.