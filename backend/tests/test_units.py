import pytest

from app.extraction.schemas import ExtractedItem, ExtractedOrder
from app.matching.result import MatchResult, MatchStatus
from app.matching.retrieval import Candidate
from app.matching.units import unit_problems, units_compatible

BEARING = Candidate(
    product_id=4, sku="BRG-6204", name="Ball bearing 6204-2RS", score=1.0, unit="pcs"
)


def matched() -> MatchResult:
    return MatchResult(MatchStatus.MATCHED, "ok", product=BEARING)


def order_with(*units) -> ExtractedOrder:
    items = [
        ExtractedItem(raw_text=f"item {i}", quantity=1, unit=unit)
        for i, unit in enumerate(units)
    ]
    return ExtractedOrder(is_order_request=True, items=items)


@pytest.mark.parametrize(
    "customer, product",
    [("pcs", "pcs"), ("PCS", "pcs"), ("pieces", "pcs"), ("pc.", "pcs"),
     (None, "pcs"), ("", "pcs"), ("  ", "pcs")],
)
def test_compatible_units(customer, product):
    assert units_compatible(customer, product)


@pytest.mark.parametrize(
    "customer, product", [("boxes", "pcs"), ("kg", "pcs"), ("pcs", "kg")]
)
def test_incompatible_units(customer, product):
    assert not units_compatible(customer, product)


def test_box_unit_for_a_piece_product_is_a_problem():
    problems = unit_problems(order_with("boxes"), [matched()])
    assert len(problems) == 1
    assert "boxes" in problems[0] and "BRG-6204" in problems[0] and "pcs" in problems[0]


def test_matching_or_missing_units_are_fine():
    assert unit_problems(order_with("pcs", None), [matched(), matched()]) == []


def test_unmatched_items_are_not_unit_checked():
    not_found = MatchResult(MatchStatus.NOT_FOUND, "no match")
    assert unit_problems(order_with("boxes"), [not_found]) == []


def test_problem_names_the_right_item_number():
    problems = unit_problems(order_with("pcs", "boxes"), [matched(), matched()])
    assert len(problems) == 1 and problems[0].startswith("Item 2:")