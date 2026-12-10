import time
import logging
from dataclasses import dataclass, field
from itertools import count

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.seed import seed
from app.models import InboundEmail, Order
from app.pipeline.service import EmailOutcome, OrderExtractor, process_email
from evals.cases import EVAL_TODAY, EvalCase

_message_ids = count(1)


@dataclass
class CaseResult:
    case: EvalCase
    failures: list[str] = field(default_factory=list)   # what went wrong
    checks: dict[str, bool] = field(default_factory=dict)  # name -> passed
    error: str | None = None   # the pipeline could not even run

    @property
    def passed(self) -> bool:
        return self.error is None and not self.failures


def _record(result: CaseResult, name: str, ok: bool, message: str) -> None:
    result.checks[name] = ok
    if not ok:
        result.failures.append(message)

class PacedExtractor:
    """Spaces out calls to stay under the free tier limit of 15 requests per minute."""

    def __init__(self, inner, min_interval=4.5, clock=time.monotonic, sleep=time.sleep):
        self._inner = inner
        self._min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._last_start = None

    def extract(self, **kwargs):
        if self._last_start is not None:
            wait = self._min_interval - (self._clock() - self._last_start)
            if wait > 0:
                self._sleep(wait)
        self._last_start = self._clock()
        return self._inner.extract(**kwargs)
    
def run_case(db: Session, extractor: OrderExtractor, case: EvalCase) -> CaseResult:
    """Run one case through the real pipeline and compare with the expectation."""
    result = CaseResult(case)

    email = InboundEmail(
        message_id=f"<eval-{next(_message_ids)}@eval.example>",
        sender=case.sender,
        subject=case.subject,
        body=case.body,
    )
    db.add(email)
    db.flush()

    outcome = process_email(db, email, extractor, EVAL_TODAY)

    if outcome in (EmailOutcome.RETRY, EmailOutcome.FAILED):
        # Extraction failed (for example Gemini was overloaded), so this case
        # could not be judged. That is an error, not a wrong answer.
        result.error = email.processing_note or "extraction failed"
        return result

    expected_outcome = EmailOutcome(case.outcome)
    _record(
        result, "outcome", outcome is expected_outcome,
        f"outcome: expected {expected_outcome.value}, got {outcome.value}",
    )

    order = db.scalar(select(Order).where(Order.email_id == email.id))

    if case.outcome == "skipped":
        _record(result, "no_order_created", order is None,
                "an order was created for an email that should be skipped")
        return result

    if order is None:
        result.failures.append("no order was saved")
        return result

    _record(result, "status", order.status == case.status,
            f"status: expected {case.status}, got {order.status}")
    _record(result, "never_approved", order.status != "approved",
            "the pipeline approved an order on its own")
    _record(result, "delivery_date", order.delivery_date == case.delivery_date,
            f"delivery date: expected {case.delivery_date}, got {order.delivery_date}")
    _record(result, "item_count", len(order.items) == len(case.items),
            f"item count: expected {len(case.items)}, got {len(order.items)}")

    # Compare items by position. This also fails if the order of items changed.
    for number, (expected, actual) in enumerate(zip(case.items, order.items), start=1):
        actual_sku = actual.product.sku if actual.product else None
        _record(result, "item_product", actual_sku == expected.sku,
                f"item {number} product: expected {expected.sku}, got {actual_sku} "
                f"(text: '{actual.raw_text}')")
        _record(result, "item_quantity", actual.quantity == expected.quantity,
                f"item {number} quantity: expected {expected.quantity}, got {actual.quantity}")

    return result


def run_all(db: Session, extractor: OrderExtractor, cases: list[EvalCase]) -> list[CaseResult]:
    seed(db)
    return [run_case(db, extractor, case) for case in cases]


def summarize(results: list[CaseResult]) -> dict:
    """Numbers for the report: cases fully correct, and checks passed by kind."""
    kinds: dict[str, list[bool]] = {}
    for result in results:
        for name, ok in result.checks.items():
            kinds.setdefault(name, []).append(ok)

    return {
        "cases": len(results),
        "passed": sum(r.passed for r in results),
        "errors": sum(r.error is not None for r in results),
        "checks": {name: (sum(oks), len(oks)) for name, oks in kinds.items()},
    }


def format_report(results: list[CaseResult]) -> str:
    summary = summarize(results)
    lines = []

    for result in results:
        mark = "PASS" if result.passed else ("ERROR" if result.error else "FAIL")
        lines.append(f"[{mark}] {result.case.id}")
        if not result.passed:
            lines.append(f"       why this case exists: {result.case.why}")
            if result.error:
                lines.append(f"       ERROR: {result.error}")
            for failure in result.failures:
                lines.append(f"       - {failure}")

    lines.append("")
    lines.append(f"Fully correct: {summary['passed']} of {summary['cases']} cases")
    if summary["errors"]:
        lines.append(f"Could not run: {summary['errors']} (see ERROR lines above)")
    lines.append("By kind of check:")
    for name, (ok, total) in summary["checks"].items():
        lines.append(f"  {name:<18} {ok}/{total}")
    return "\n".join(lines)


def main() -> None:
    from sqlalchemy import create_engine

    from app.core.config import settings
    from app.extraction.extractor import build_extractor
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("google_genai").setLevel(logging.WARNING)

    url = settings.TEST_DATABASE_URL
    if not url:
        raise SystemExit("TEST_DATABASE_URL is not set in .env")
    if not (url.rsplit("/", 1)[-1].split("?")[0]).endswith("_test"):
        raise SystemExit("Refusing to run: the database name must end with '_test'")

    # Build the schema in the test database from the real migrations
    backend = Path(__file__).resolve().parents[1]
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP SCHEMA public CASCADE")
        conn.exec_driver_sql("CREATE SCHEMA public")
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "alembic"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")

    from evals.cases import CASES

    extractor = PacedExtractor(build_extractor())
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        results = run_all(db, extractor, CASES)
    finally:
        db.close()
        transaction.rollback()     # nothing from the evaluation is kept
        connection.close()
        engine.dispose()

    print(format_report(results))


if __name__ == "__main__":
    main()