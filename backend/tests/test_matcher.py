import pytest

from app.db.seed import seed
from app.matching.matcher import match_description
from app.matching.result import MatchStatus


@pytest.fixture()
def catalogue(db):
    seed(db)
    return db


@pytest.mark.parametrize(
    "description, expected_sku",
    [
        ("hex screw M8 x 50 zinc plated", "SCR-M8-50"),
        ("hex screw M8 x 40 zinc plated", "SCR-M8-40"),
        ("hex nut M8", "NUT-M8"),
        ("ball bearing 6204-2RS", "BRG-6204"),
        ("ball bearing 6205-2RS", "BRG-6205"),
    ],
)
def test_clear_requests_match_the_right_product(catalogue, description, expected_sku):
    result = match_description(catalogue, description)
    assert result.status is MatchStatus.MATCHED
    assert result.product.sku == expected_sku


def test_missing_length_is_ambiguous(catalogue):
    result = match_description(catalogue, "M8 screws")
    assert result.status is MatchStatus.AMBIGUOUS
    assert {c.sku for c in result.candidates} == {"SCR-M8-40", "SCR-M8-50"}


def test_unknown_product_is_not_found(catalogue):
    result = match_description(catalogue, "hydraulic pump HP-300")
    assert result.status is MatchStatus.NOT_FOUND


def test_unknown_part_number_is_not_found(catalogue):
    result = match_description(catalogue, "ball bearing 6300-2RS")
    assert result.status is MatchStatus.NOT_FOUND


def test_blank_description_is_not_found(catalogue):
    assert match_description(catalogue, "   ").status is MatchStatus.NOT_FOUND

def test_wrong_size_for_the_only_candidate_is_not_found(catalogue):
    # Only one hex nut exists (M8). A request for M10 must not match it.
    result = match_description(catalogue, "hex nut M10")
    assert result.status is MatchStatus.NOT_FOUND
    assert "10" in result.reason