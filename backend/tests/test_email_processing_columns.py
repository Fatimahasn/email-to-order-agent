from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import InboundEmail


def new_email(**overrides) -> InboundEmail:
    data = {
        "message_id": f"<{uuid4()}@test.example>",
        "sender": "buyer@test.example",
        "subject": "Order",
        "body": "100 pcs hex nut M8.",
    }
    data.update(overrides)
    return InboundEmail(**data)


def test_new_email_starts_pending_with_zero_attempts(db):
    email = new_email()
    db.add(email)
    db.flush()
    db.refresh(email)

    assert email.processing_status == "pending"
    assert email.processing_attempts == 0
    assert email.processing_note is None


@pytest.mark.parametrize("status", ["pending", "processed", "skipped", "failed"])
def test_valid_processing_statuses_accepted(db, status):
    email = new_email(processing_status=status)
    db.add(email)
    db.flush()
    assert email.id is not None


def test_invalid_processing_status_rejected(db):
    db.add(new_email(processing_status="done"))
    with pytest.raises(IntegrityError):
        db.flush()