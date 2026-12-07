from datetime import date, timedelta

from app.extraction.schemas import ExtractedOrder

MAX_DAYS_AHEAD = 365


def validate_extraction(order: ExtractedOrder, today: date) -> list[str]:
    """Rule-based checks on the LLM output. Returns a list of problems (empty = fine)."""
    if not order.is_order_request:
        return ["The email does not look like an order request."]

    problems: list[str] = []

    if not order.items:
        problems.append("No products found in the email.")

    if order.delivery_date is None:
        problems.append("Delivery date missing or unclear.")
    elif order.delivery_date < today:
        problems.append(f"Delivery date {order.delivery_date} is in the past.")
    elif order.delivery_date > today + timedelta(days=MAX_DAYS_AHEAD):
        problems.append(
            f"Delivery date {order.delivery_date} is more than {MAX_DAYS_AHEAD} days away."
        )

    for item in order.items:
        text = item.raw_text.strip()
        if not text:
            problems.append("An item has an empty product description.")
            continue
        if item.quantity is None:
            problems.append(f"Quantity missing or vague for '{text}'.")

    return problems