from datetime import date, timedelta

from app.extraction.schemas import ExtractedItem, ExtractedOrder
from app.extraction.validation import MAX_DAYS_AHEAD, validate_extraction

TODAY = date(2026, 11, 27)


def make_order(**overrides) -> ExtractedOrder:
    data = {
        "is_order_request": True,
        "customer_name": "Alpine Tools",
        "delivery_date": TODAY + timedelta(days=30),
        "items": [ExtractedItem(raw_text="hex nut M8", quantity=100, unit="pcs")],
    }
    data.update(overrides)
    return ExtractedOrder(**data)


def test_valid_order_has_no_problems():
    assert validate_extraction(make_order(), TODAY) == []


def test_non_order_email_returns_single_problem():
    order = make_order(is_order_request=False, items=[], delivery_date=None)
    problems = validate_extraction(order, TODAY)
    assert problems == ["The email does not look like an order request."]


def test_no_items_is_a_problem():
    problems = validate_extraction(make_order(items=[]), TODAY)
    assert "No products found in the email." in problems


def test_missing_delivery_date_is_a_problem():
    problems = validate_extraction(make_order(delivery_date=None), TODAY)
    assert "Delivery date missing or unclear." in problems


def test_delivery_date_in_the_past_is_a_problem():
    problems = validate_extraction(make_order(delivery_date=date(2026, 11, 26)), TODAY)
    assert any("in the past" in p for p in problems)


def test_delivery_today_is_allowed():
    assert validate_extraction(make_order(delivery_date=TODAY), TODAY) == []


def test_delivery_more_than_a_year_away_is_a_problem():
    far = TODAY + timedelta(days=MAX_DAYS_AHEAD + 1)
    problems = validate_extraction(make_order(delivery_date=far), TODAY)
    assert any("days away" in p for p in problems)


def test_delivery_exactly_one_year_away_is_allowed():
    limit = TODAY + timedelta(days=MAX_DAYS_AHEAD)
    assert validate_extraction(make_order(delivery_date=limit), TODAY) == []


def test_missing_quantity_names_the_item():
    items = [ExtractedItem(raw_text="ball bearing 6204-2RS", quantity=None, unit="boxes")]
    problems = validate_extraction(make_order(items=items), TODAY)
    assert problems == ["Quantity missing or vague for 'ball bearing 6204-2RS'."]


def test_multiple_problems_are_all_reported():
    items = [ExtractedItem(raw_text="ball bearing 6204-2RS", quantity=None)]
    order = make_order(items=items, delivery_date=None)
    problems = validate_extraction(order, TODAY)
    assert len(problems) == 2


def test_blank_item_description_is_a_problem():
    items = [ExtractedItem(raw_text="   ", quantity=5)]
    problems = validate_extraction(make_order(items=items), TODAY)
    assert any("empty product description" in p for p in problems)