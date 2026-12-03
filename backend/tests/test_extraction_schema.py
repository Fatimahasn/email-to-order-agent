import pytest
from pydantic import ValidationError

from app.extraction.schemas import ExtractedOrder


def test_parses_json_in_the_shape_gemini_returns():
    raw = """
    {
      "is_order_request": true,
      "customer_name": "Alpine Tools Ltd",
      "delivery_date": "2027-03-20",
      "items": [
        {"raw_text": "hex nut M8", "quantity": 100, "unit": "pcs"},
        {"raw_text": "ball bearing 6204-2RS", "quantity": null, "unit": "boxes"}
      ],
      "should_flag_for_review": false,
      "review_reason": null
    }
    """
    order = ExtractedOrder.model_validate_json(raw)

    assert order.delivery_date.isoformat() == "2027-03-20"
    assert order.items[0].quantity == 100
    assert order.items[1].quantity is None
    assert order.items[1].unit == "boxes"


def test_is_order_request_is_required():
    with pytest.raises(ValidationError):
        ExtractedOrder.model_validate_json('{"items": []}')


def test_quantity_zero_is_rejected():
    raw = '{"is_order_request": true, "items": [{"raw_text": "nut", "quantity": 0}]}'
    with pytest.raises(ValidationError):
        ExtractedOrder.model_validate_json(raw)


def test_date_that_is_not_iso_is_rejected():
    raw = '{"is_order_request": true, "delivery_date": "20 March", "items": []}'
    with pytest.raises(ValidationError):
        ExtractedOrder.model_validate_json(raw)