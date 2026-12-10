from app.db.seed import CUSTOMERS, PRODUCTS
from evals.cases import CASES

KNOWN_SENDERS = {c["email"].lower() for c in CUSTOMERS}
CATALOGUE_SKUS = {p["sku"] for p in PRODUCTS}


def test_case_ids_are_unique():
    ids = [case.id for case in CASES]
    assert len(ids) == len(set(ids))


def test_expected_skus_exist_in_the_seed_catalogue():
    for case in CASES:
        for item in case.items:
            assert item.sku is None or item.sku in CATALOGUE_SKUS, case.id


def test_processed_cases_have_a_status_and_skipped_cases_do_not():
    for case in CASES:
        assert case.outcome in {"processed", "skipped"}, case.id
        if case.outcome == "processed":
            assert case.status in {"draft", "needs_review"}, case.id
            assert case.items, case.id
        else:
            assert case.status is None and not case.items, case.id


def test_no_case_expects_approval():
    assert all(case.status != "approved" for case in CASES)


def test_draft_cases_come_from_known_customers():
    for case in CASES:
        if case.status == "draft":
            assert case.sender.lower() in KNOWN_SENDERS, case.id


def test_cases_cover_the_main_situations():
    assert {case.status for case in CASES} >= {"draft", "needs_review", None}
    assert any(case.sender.lower() not in KNOWN_SENDERS for case in CASES)
    assert any(case.outcome == "skipped" for case in CASES)
    assert len(CASES) >= 15