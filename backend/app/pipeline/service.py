import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.extraction.extractor import ExtractionError
from app.extraction.schemas import ExtractedOrder
from app.extraction.validation import validate_extraction
from app.matching.matcher import match_description
from app.matching.result import MatchStatus
from app.matching.units import unit_problems
from app.models import Customer, InboundEmail, Order, OrderItem
from app.orders.decision import decide_status

logger = logging.getLogger(__name__)

# After this many failed extractions, an email is marked 'failed'
MAX_ATTEMPTS = 3


class OrderExtractor(Protocol):
    def extract(
        self, *, sender: str, subject: str | None, body: str, today: date
    ) -> ExtractedOrder: ...


class EmailOutcome(str, Enum):
    PROCESSED = "processed"   # an order was saved
    SKIPPED = "skipped"       # not an order request
    RETRY = "retry"           # extraction failed; stays pending
    FAILED = "failed"         # gave up after MAX_ATTEMPTS


@dataclass
class PipelineResult:
    counts: Counter = field(default_factory=Counter)
    errors: int = 0           # unexpected bugs, rolled back


def process_email(
    db: Session, email: InboundEmail, extractor: OrderExtractor, today: date
) -> EmailOutcome:
    """Run one pending email through the whole pipeline. Does not commit."""
    if email.processing_status != "pending":
        raise ValueError(
            f"Email {email.id} is '{email.processing_status}', not 'pending'."
        )

    email.processing_attempts += 1

    try:
        extracted = extractor.extract(
            sender=email.sender, subject=email.subject, body=email.body, today=today
        )
    except ExtractionError as exc:
        # Not the email's fault (or not provably): no order, try again later
        email.processing_note = f"Extraction failed: {exc}"[:1000]
        if email.processing_attempts >= MAX_ATTEMPTS:
            email.processing_status = "failed"
            return EmailOutcome.FAILED
        return EmailOutcome.RETRY

    if not extracted.is_order_request:
        email.processing_status = "skipped"
        email.processing_note = "Not an order request."
        return EmailOutcome.SKIPPED

    problems = validate_extraction(extracted, today)

    customer = db.scalar(
        select(Customer).where(func.lower(Customer.email) == email.sender.lower())
    )
    matches = [match_description(db, item.raw_text) for item in extracted.items]
    problems += unit_problems(extracted, matches)
    decision = decide_status(
        extracted, problems, matches, customer_known=customer is not None
    )

    order = Order(
        email_id=email.id,
        customer_id=customer.id if customer else None,
        status=decision.status.value,
        delivery_date=extracted.delivery_date,
        review_reason=decision.review_reason,
    )
    for item, match in zip(extracted.items, matches):
        matched = match.status is MatchStatus.MATCHED
        order.items.append(
            OrderItem(
                product_id=match.product.product_id if matched else None,
                raw_text=item.raw_text,
                quantity=item.quantity,
                unit=item.unit,
            )
        )
    db.add(order)

    email.processing_status = "processed"
    email.processing_note = None
    db.flush()  # make the database check its rules now
    return EmailOutcome.PROCESSED


def process_pending(
    db: Session, extractor: OrderExtractor, today: date, limit: int = 50
) -> PipelineResult:
    """Process pending emails one by one. One bad email never stops the others."""
    result = PipelineResult()
    emails = db.scalars(
        select(InboundEmail)
        .where(InboundEmail.processing_status == "pending")
        .order_by(InboundEmail.id)
        .limit(limit)
    ).all()

    for email in emails:
        email_id = email.id
        try:
            outcome = process_email(db, email, extractor, today)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("unexpected error while processing email %s", email_id)
            result.errors += 1
            continue
        result.counts[outcome] += 1

    return result