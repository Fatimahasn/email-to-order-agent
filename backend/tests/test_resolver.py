import pytest

from app.matching.resolver import resolve
from app.matching.result import MatchStatus
from app.matching.retrieval import Candidate


def cand(sku: str, name: str, score: float) -> Candidate:
    return Candidate(product_id=1, sku=sku, name=name, score=score)


SCR40 = cand("SCR-M8-40", "Hex screw M8 x 40 mm, zinc plated", 0.77)
SCR50 = cand("SCR-M8-50", "Hex screw M8 x 50 mm, zinc plated", 0.94)
NUT = cand("NUT-M8", "Hex nut M8, zinc plated", 1.0)
BRG4 = cand("BRG-6204", "Ball bearing 6204-2RS", 0.90)
BRG5 = cand("BRG-6205", "Ball bearing 6205-2RS", 0.89)


def test_no_candidates_is_not_found():
    result = resolve("hydraulic pump HP-300", [])
    assert result.status is MatchStatus.NOT_FOUND
    assert result.product is None


def test_single_candidate_is_matched():
    result = resolve("hex nut M8", [NUT])
    assert result.status is MatchStatus.MATCHED
    assert result.product == NUT


def test_wrong_size_is_removed_by_the_number_check():
    result = resolve("hex screw M8 x 50 zinc plated", [SCR50, SCR40])
    assert result.status is MatchStatus.MATCHED
    assert result.product.sku == "SCR-M8-50"


def test_wrong_bearing_ranked_first_is_still_rejected():
    # The text score prefers 6204 here, but the customer wrote 6205
    result = resolve("ball bearing 6205-2RS", [BRG4, BRG5])
    assert result.status is MatchStatus.MATCHED
    assert result.product.sku == "BRG-6205"


def test_all_candidates_rejected_is_not_found_and_names_the_number():
    result = resolve("ball bearing 6300-2RS", [BRG4, BRG5])
    assert result.status is MatchStatus.NOT_FOUND
    assert "6300" in result.reason


def test_tied_candidates_are_ambiguous():
    tied = [cand("SCR-M8-40", SCR40.name, 0.73), cand("SCR-M8-50", SCR50.name, 0.73)]
    result = resolve("M8 screws", tied)
    assert result.status is MatchStatus.AMBIGUOUS
    assert result.product is None
    assert {c.sku for c in result.candidates} == {"SCR-M8-40", "SCR-M8-50"}
    assert "SCR-M8-40" in result.reason and "SCR-M8-50" in result.reason


def test_clear_winner_among_several_is_matched():
    weak_screw = cand("SCR-M8-50", SCR50.name, 0.60)
    result = resolve("hex nut", [NUT, weak_screw])
    assert result.status is MatchStatus.MATCHED
    assert result.product.sku == "NUT-M8"


def test_quantity_in_description_does_not_reject_the_product():
    result = resolve("200 pcs hex screw M8 x 50", [SCR50])
    assert result.status is MatchStatus.MATCHED


def test_every_result_has_a_reason():
    results = [
        resolve("x", []),
        resolve("hex nut M8", [NUT]),
        resolve("ball bearing 6300-2RS", [BRG4, BRG5]),
        resolve("M8 screws", [cand("SCR-M8-40", SCR40.name, 0.73), cand("SCR-M8-50", SCR50.name, 0.73)]),
    ]
    assert all(r.reason.strip() for r in results)