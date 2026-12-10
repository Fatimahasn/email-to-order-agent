import pytest

from app.db.seed import seed
from app.matching.retrieval import find_candidates


@pytest.fixture()
def catalogue(db):
    seed(db)
    return db


def skus(candidates) -> list[str]:
    return [c.sku for c in candidates]


def test_exact_description_ranks_correct_product_first(catalogue):
    result = find_candidates(catalogue, "hex nut M8")
    assert result[0].sku == "NUT-M8"
    assert result[0].score == pytest.approx(1.0)


def test_unrelated_description_finds_nothing(catalogue):
    assert find_candidates(catalogue, "hydraulic pump HP-300") == []


def test_vague_description_returns_both_screws_tied(catalogue):
    result = find_candidates(catalogue, "M8 screws")
    assert skus(result) == ["SCR-M8-40", "SCR-M8-50"]   # tie broken by SKU
    assert result[0].score == pytest.approx(result[1].score)


def test_text_similarity_alone_cannot_separate_neighbouring_sizes(catalogue):
    # The customer asked for 50 mm, yet the 40 mm screw is still a close second.
    # This is why a separate number check exists.
    result = find_candidates(catalogue, "hex screw M8 x 50 zinc plated")
    assert skus(result)[:2] == ["SCR-M8-50", "SCR-M8-40"]
    assert result[0].score - result[1].score < 0.2


def test_neighbouring_bearings_are_both_candidates(catalogue):
    result = find_candidates(catalogue, "ball bearing 6204-2RS")
    assert skus(result)[:2] == ["BRG-6204", "BRG-6205"]


def test_blank_description_returns_nothing(catalogue):
    assert find_candidates(catalogue, "   ") == []


def test_limit_is_respected(catalogue):
    result = find_candidates(catalogue, "M8 screws", min_score=0.0, limit=2)
    assert len(result) == 2


def test_higher_min_score_removes_weaker_candidates(catalogue):
    result = find_candidates(catalogue, "ball bearing 6204-2RS", min_score=0.9)
    assert skus(result) == ["BRG-6204"]


def test_empty_catalogue_returns_nothing(db):
    assert find_candidates(db, "hex nut M8") == []

def test_candidates_carry_the_product_unit(catalogue):
    assert find_candidates(catalogue, "hex nut M8")[0].unit == "pcs"