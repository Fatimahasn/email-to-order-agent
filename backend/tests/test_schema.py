from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.models import Customer, InboundEmail, Order, OrderItem, Product


def make_email(message_id: str | None = None) -> InboundEmail:
    return InboundEmail(
        message_id=message_id or f"<{uuid4()}@test.example>",
        sender="buyer@test.example",
        subject="Order",
        body="Please send 10 pcs hex nut M8.",
    )


def make_order(db, status: str = "draft") -> Order:
    email = make_email()
    db.add(email)
    db.flush()
    order = Order(email_id=email.id, status=status)
    db.add(order)
    db.flush()
    return order


def test_duplicate_message_id_rejected(db):
    db.add(make_email("<dup@test.example>"))
    db.flush()
    db.add(make_email("<dup@test.example>"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_invalid_order_status_rejected(db):
    email = make_email()
    db.add(email)
    db.flush()
    db.add(Order(email_id=email.id, status="shipped"))
    with pytest.raises(IntegrityError):
        db.flush()


@pytest.mark.parametrize("status", ["draft", "approved", "rejected", "needs_review"])
def test_valid_statuses_accepted(db, status):
    order = make_order(db, status)
    assert order.id is not None


def test_one_order_per_email(db):
    order = make_order(db)
    db.add(Order(email_id=order.email_id, status="draft"))
    with pytest.raises(IntegrityError):
        db.flush()


@pytest.mark.parametrize("bad_quantity", [0, -5])
def test_quantity_must_be_positive(db, bad_quantity):
    order = make_order(db)
    db.add(OrderItem(order_id=order.id, raw_text="hex nut", quantity=bad_quantity))
    with pytest.raises(IntegrityError):
        db.flush()


def test_quantity_may_be_null(db):
    order = make_order(db)
    item = OrderItem(order_id=order.id, raw_text="a couple of boxes", quantity=None)
    db.add(item)
    db.flush()
    assert item.id is not None


def test_deleting_order_cascades_to_items(db):
    order = make_order(db)
    db.add_all([
        OrderItem(order_id=order.id, raw_text="hex nut", quantity=1),
        OrderItem(order_id=order.id, raw_text="hex screw", quantity=2),
    ])
    db.flush()

    # A Core delete bypasses the ORM, so this tests the DATABASE's ON DELETE CASCADE
    db.execute(delete(Order).where(Order.id == order.id))

    remaining = db.scalar(select(func.count()).select_from(OrderItem))
    assert remaining == 0


def test_order_items_relationship(db):
    order = make_order(db)
    order.items.append(OrderItem(raw_text="hex nut", quantity=3))
    db.flush()
    assert order.items[0].order_id == order.id


def test_negative_price_rejected(db):
    db.add(Product(sku="BAD-1", name="Bad", unit_price=Decimal("-1.00")))
    with pytest.raises(IntegrityError):
        db.flush()


def test_duplicate_sku_rejected(db):
    db.add(Product(sku="DUP-1", name="First", unit_price=Decimal("1.00")))
    db.flush()
    db.add(Product(sku="DUP-1", name="Second", unit_price=Decimal("2.00")))
    with pytest.raises(IntegrityError):
        db.flush()


def test_duplicate_customer_email_rejected(db):
    db.add(Customer(name="A", email="same@test.example"))
    db.flush()
    db.add(Customer(name="B", email="same@test.example"))
    with pytest.raises(IntegrityError):
        db.flush()