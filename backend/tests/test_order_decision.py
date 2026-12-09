import itertools
from datetime import date

import pytest

from app.extraction.schemas import ExtractedItem, ExtractedOrder
from app.matching.result import MatchResult, MatchStatus
from app.matching.retrieval import Candidate
from app.orders.decision import OrderStatus, decide_status

NUT = Candidate(product_id=3, sku="NUT-M8", name="Hex nut M8, zinc plated", score=1.0)


def matched() -> MatchResult:
    return MatchResult(MatchStatus.MATCHED, "'hex nut M8' matches NUT-M8.", product=NUT)


def ambiguous() -> MatchResult:
    return MatchResult(
        MatchStatus.AMBIGUOUS,
        "'M8 screws' fits several products equally well: SCR-M8-40, SCR-M8-50.",
    )


def not_found() -> MatchResult:
    return MatchResult(
        MatchStatus.NOT_FOUND, "No catalogue product resembles 'hydraulic pump HP-300'."
    )


def make_order(n_items: int = 1, **overrides) -> ExtractedOrder:
    data = {
        "is_order_request": True,
        "delivery_date": date(2027, 3, 20),
        "items": [ExtractedItem(raw_text=f"item {i}", quantity=1) for i in range(n_items)],
    }
    data.update(overrides)
    return ExtractedOrder(**data)


def decide(order=None, problems=None, matches=None, known=True):
    order = order or make_order()
    if matches is None:
        matches = [matched() for _ in order.items]
    return decide_status(order, problems or [], matches, customer_known=known)


def test_clean_order_becomes_draft():
    decision = decide()
    assert decision.status is OrderStatus.DRAFT
    assert decision.reasons == ()
    assert decision.review_reason is None


def test_unknown_customer_needs_review():
    decision = decide(known=False)
    assert decision.status is OrderStatus.NEEDS_REVIEW
    assert "not a known customer" in decision.review_reason


def test_extractor_flag_needs_review_and_keeps_its_reason():
    order = make_order(should_flag_for_review=True, review_reason="Two conflicting dates.")
    decision = decide(order)
    assert decision.status is OrderStatus.NEEDS_REVIEW
    assert "Two conflicting dates." in decision.review_reason


def test_extractor_flag_without_reason_gets_a_default():
    decision = decide(make_order(should_flag_for_review=True))
    assert decision.status is OrderStatus.NEEDS_REVIEW
    assert decision.reasons  # never a flag without an explanation


def test_validator_problems_need_review():
    decision = decide(problems=["Delivery date missing or unclear."])
    assert decision.status is OrderStatus.NEEDS_REVIEW
    assert "Delivery date missing or unclear." in decision.review_reason


@pytest.mark.parametrize("bad_match", [ambiguous(), not_found()])
def test_unmatched_item_needs_review(bad_match):
    decision = decide(matches=[bad_match])
    assert decision.status is OrderStatus.NEEDS_REVIEW


def test_reason_names_which_item_is_the_problem():
    order = make_order(n_items=2)
    decision = decide(order, matches=[matched(), ambiguous()])
    assert any(reason.startswith("Item 2:") for reason in decision.reasons)
    assert not any(reason.startswith("Item 1:") for reason in decision.reasons)


def test_all_reasons_are_collected_not_just_the_first():
    order = make_order(n_items=2, should_flag_for_review=True, review_reason="Odd email.")
    decision = decide(
        order,
        problems=["Delivery date missing or unclear."],
        matches=[ambiguous(), not_found()],
        known=False,
    )

    text = decision.review_reason
    assert "not a known customer" in text
    assert "Odd email." in text
    assert "Delivery date missing or unclear." in text
    assert "Item 1:" in text
    assert "Item 2:" in text
    assert len(decision.reasons) == 5

def test_duplicate_reasons_are_reported_once():
    decision = decide(problems=["Same problem.", "Same problem."])
    assert decision.reasons.count("Same problem.") == 1


def test_order_without_items_needs_review():
    order = make_order(n_items=0)
    decision = decide_status(
        order, ["No products found in the email."], [], customer_known=True
    )
    assert decision.status is OrderStatus.NEEDS_REVIEW


def test_mismatched_number_of_results_is_a_programming_error():
    order = make_order(n_items=2)
    with pytest.raises(ValueError):
        decide_status(order, [], [matched()], customer_known=True)


def test_review_reason_is_a_readable_list():
    decision = decide(problems=["First.", "Second."])
    assert decision.review_reason == "- First.\n- Second."


def test_only_draft_or_needs_review_is_ever_returned():
    # Try every combination of signals. 'draft' must happen exactly when
    # everything is clean, and 'approved' / 'rejected' must never happen.
    match_options = {"matched": matched(), "ambiguous": ambiguous(), "not_found": not_found()}

    for flagged, problems, match_key, known in itertools.product(
        [True, False], [[], ["a problem"]], match_options, [True, False]
    ):
        order = make_order(should_flag_for_review=flagged)
        decision = decide_status(
            order, problems, [match_options[match_key]], customer_known=known
        )
        everything_clean = (
            not flagged and not problems and match_key == "matched" and known
        )

        assert decision.status in {OrderStatus.DRAFT, OrderStatus.NEEDS_REVIEW}
        assert (decision.status is OrderStatus.DRAFT) == everything_clean