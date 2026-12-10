from datetime import date
from itertools import count

import pytest
from sqlalchemy import func, select

from app.db.seed import seed
from app.extraction.extractor import ExtractionError
from app.extraction.schemas import ExtractedItem, ExtractedOrder
from app.models import InboundEmail, Order, Product
from app.pipeline.service import (
    MAX_ATTEMPTS,
    EmailOutcome,
    process_email,
    process_pending,
)

TODAY = date(2026, 12, 9)
_ids = count(1)


class FakeExtractor:
    """Stands in for Gemini: returns a fixed order, raises an error, or calls a handler."""

    def __init__(self, result=None, error=None, handler=None):
        self.result = result
        self.error = error
        self.handler = handler
        self.calls = []

    def extract(self, *, sender, subject, body, today):
        self.calls.append(
            {"sender": sender, "subject": subject, "body": body, "today": today}
        )
        if self.handler:
            return self.handler(body)
        if self.error:
            raise self.error
        return self.result


def extracted(items=None, **overrides) -> ExtractedOrder:
    data = {
        "is_order_request": True,
        "customer_name": "Alpine Tools",
        "delivery_date": date(2027, 3, 20),
        "items": items
        if items is not None
        else [ExtractedItem(raw_text="hex nut M8", quantity=100, unit="pcs")],
    }
    data.update(overrides)
    return ExtractedOrder(**data)


def add_email(db, sender="orders@alpinetools.example", body="100 pcs hex nut M8.", **extra):
    email = InboundEmail(
        message_id=f"<{next(_ids)}@test.example>",
        sender=sender,
        subject="Order",
        body=body,
        **extra,
    )
    db.add(email)
    db.commit()
    return email


def get_order(db, email):
    return db.scalar(select(Order).where(Order.email_id == email.id))


def order_count(db) -> int:
    return db.scalar(select(func.count()).select_from(Order))


@pytest.fixture()
def catalogue(db):
    seed(db)
    return db


# ---- orders that get saved --------------------------------------------------

def test_clean_order_becomes_draft_with_matched_item(catalogue):
    email = add_email(catalogue)
    nut = catalogue.scalar(select(Product).where(Product.sku == "NUT-M8"))

    outcome = process_email(catalogue, email, FakeExtractor(extracted()), TODAY)

    order = get_order(catalogue, email)
    item = order.items[0]
    assert outcome is EmailOutcome.PROCESSED
    assert order.status == "draft"
    assert order.review_reason is None
    assert order.delivery_date == date(2027, 3, 20)
    assert order.customer_id is not None
    assert (item.product_id, item.quantity, item.unit, item.raw_text) == (
        nut.id, 100, "pcs", "hex nut M8",
    )
    assert email.processing_status == "processed"
    assert email.processing_attempts == 1
    assert email.processing_note is None


def test_unknown_sender_needs_review(catalogue):
    email = add_email(catalogue, sender="stranger@unknown.example")

    process_email(catalogue, email, FakeExtractor(extracted()), TODAY)

    order = get_order(catalogue, email)
    assert order.status == "needs_review"
    assert order.customer_id is None
    assert "not a known customer" in order.review_reason


def test_customer_lookup_ignores_case(catalogue):
    email = add_email(catalogue, sender="Orders@AlpineTools.Example")

    process_email(catalogue, email, FakeExtractor(extracted()), TODAY)

    assert get_order(catalogue, email).customer_id is not None


def test_ambiguous_item_needs_review_and_keeps_customer_text(catalogue):
    email = add_email(catalogue)
    items = [ExtractedItem(raw_text="M8 screws", quantity=500, unit="pcs")]

    process_email(catalogue, email, FakeExtractor(extracted(items)), TODAY)

    order = get_order(catalogue, email)
    item = order.items[0]
    assert order.status == "needs_review"
    assert "SCR-M8-40" in order.review_reason
    assert item.product_id is None
    assert (item.raw_text, item.quantity) == ("M8 screws", 500)


def test_unknown_product_needs_review(catalogue):
    email = add_email(catalogue)
    items = [ExtractedItem(raw_text="hydraulic pump HP-300", quantity=10, unit="pcs")]

    process_email(catalogue, email, FakeExtractor(extracted(items)), TODAY)

    order = get_order(catalogue, email)
    assert order.status == "needs_review"
    assert order.items[0].product_id is None


def test_vague_quantity_is_stored_as_null_and_flagged(catalogue):
    email = add_email(catalogue)
    items = [ExtractedItem(raw_text="ball bearing 6204-2RS", quantity=None, unit="boxes")]

    process_email(catalogue, email, FakeExtractor(extracted(items)), TODAY)

    order = get_order(catalogue, email)
    item = order.items[0]
    assert order.status == "needs_review"
    assert "Quantity missing" in order.review_reason
    assert item.quantity is None
    assert item.product_id is not None      # the bearing itself was still matched


def test_past_delivery_date_needs_review(catalogue):
    email = add_email(catalogue)

    process_email(
        catalogue, email, FakeExtractor(extracted(delivery_date=date(2026, 12, 1))), TODAY
    )

    order = get_order(catalogue, email)
    assert order.status == "needs_review"
    assert "in the past" in order.review_reason


def test_extractor_receives_the_email_and_todays_date(catalogue):
    email = add_email(catalogue, body="Please send 100 hex nuts.")
    fake = FakeExtractor(extracted())

    process_email(catalogue, email, fake, TODAY)

    assert fake.calls == [
        {
            "sender": "orders@alpinetools.example",
            "subject": "Order",
            "body": "Please send 100 hex nuts.",
            "today": TODAY,
        }
    ]


# ---- emails that do not become orders --------------------------------------

def test_non_order_email_is_skipped_without_creating_an_order(catalogue):
    email = add_email(catalogue, body="Our monthly newsletter")
    not_an_order = extracted(is_order_request=False, items=[], delivery_date=None)

    outcome = process_email(catalogue, email, FakeExtractor(not_an_order), TODAY)

    assert outcome is EmailOutcome.SKIPPED
    assert email.processing_status == "skipped"
    assert email.processing_note == "Not an order request."
    assert get_order(catalogue, email) is None


def test_extraction_failure_keeps_email_pending_and_creates_no_order(catalogue):
    email = add_email(catalogue)
    fake = FakeExtractor(error=ExtractionError("503 UNAVAILABLE"))

    outcome = process_email(catalogue, email, fake, TODAY)

    assert outcome is EmailOutcome.RETRY
    assert email.processing_status == "pending"
    assert email.processing_attempts == 1
    assert email.processing_note.startswith("Extraction failed")
    assert get_order(catalogue, email) is None


def test_email_fails_for_good_after_max_attempts(catalogue):
    email = add_email(catalogue)
    fake = FakeExtractor(error=ExtractionError("still down"))

    outcomes = [
        process_email(catalogue, email, fake, TODAY) for _ in range(MAX_ATTEMPTS)
    ]

    assert outcomes == [EmailOutcome.RETRY] * (MAX_ATTEMPTS - 1) + [EmailOutcome.FAILED]
    assert email.processing_status == "failed"
    assert email.processing_attempts == MAX_ATTEMPTS
    assert get_order(catalogue, email) is None


def test_email_that_is_not_pending_cannot_be_processed(catalogue):
    email = add_email(catalogue, processing_status="processed")
    with pytest.raises(ValueError):
        process_email(catalogue, email, FakeExtractor(extracted()), TODAY)


# ---- the batch --------------------------------------------------------------

def test_process_pending_handles_only_pending_emails(catalogue):
    add_email(catalogue, body="a")
    add_email(catalogue, body="b")
    add_email(catalogue, body="c", processing_status="processed")
    add_email(catalogue, body="d", processing_status="skipped")
    fake = FakeExtractor(extracted())

    result = process_pending(catalogue, fake, TODAY)

    assert len(fake.calls) == 2
    assert result.counts[EmailOutcome.PROCESSED] == 2
    assert order_count(catalogue) == 2


def test_running_the_batch_twice_creates_no_duplicates(catalogue):
    add_email(catalogue, body="a")
    add_email(catalogue, body="b")

    process_pending(catalogue, FakeExtractor(extracted()), TODAY)
    second = FakeExtractor(extracted())
    process_pending(catalogue, second, TODAY)

    assert second.calls == []
    assert order_count(catalogue) == 2


def test_one_unexpected_error_does_not_stop_the_batch(catalogue):
    def handler(body):
        if body == "boom":
            raise RuntimeError("a bug")
        return extracted()

    broken = add_email(catalogue, body="boom")
    good = add_email(catalogue, body="fine")

    result = process_pending(catalogue, FakeExtractor(handler=handler), TODAY)

    catalogue.refresh(broken)
    assert result.errors == 1
    assert result.counts[EmailOutcome.PROCESSED] == 1
    assert broken.processing_status == "pending"        # can be retried
    assert get_order(catalogue, broken) is None
    assert get_order(catalogue, good) is not None


def test_batch_reports_each_outcome(catalogue):
    add_email(catalogue, body="order")
    add_email(catalogue, body="newsletter")
    add_email(catalogue, body="outage")

    def handler(body):
        if body == "newsletter":
            return extracted(is_order_request=False, items=[], delivery_date=None)
        if body == "outage":
            raise ExtractionError("503")
        return extracted()

    result = process_pending(catalogue, FakeExtractor(handler=handler), TODAY)

    assert result.counts[EmailOutcome.PROCESSED] == 1
    assert result.counts[EmailOutcome.SKIPPED] == 1
    assert result.counts[EmailOutcome.RETRY] == 1
    assert result.errors == 0

def test_unit_mismatch_needs_review(catalogue):
    email = add_email(catalogue)
    items = [ExtractedItem(raw_text="ball bearing 6204-2RS", quantity=3, unit="boxes")]

    process_email(catalogue, email, FakeExtractor(extracted(items)), TODAY)

    order = get_order(catalogue, email)
    assert order.status == "needs_review"
    assert "boxes" in order.review_reason
    assert order.items[0].product_id is not None     # the product itself was matched