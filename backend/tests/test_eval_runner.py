from datetime import date

import pytest

from app.extraction.extractor import ExtractionError
from app.extraction.schemas import ExtractedItem, ExtractedOrder
from evals.cases import ALPINE, EvalCase, ExpectedItem
from evals.runner import format_report, run_all, run_case, summarize, PacedExtractor


class FakeExtractor:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    def extract(self, *, sender, subject, body, today):
        if self.error:
            raise self.error
        return self.result


def nut_order(**overrides) -> ExtractedOrder:
    data = {
        "is_order_request": True,
        "delivery_date": date(2027, 3, 20),
        "items": [ExtractedItem(raw_text="hex nut M8", quantity=100, unit="pcs")],
    }
    data.update(overrides)
    return ExtractedOrder(**data)


NUT_CASE = EvalCase(
    id="nut", why="test", sender=ALPINE, subject="Order", body="100 hex nuts by 20 March",
    outcome="processed", status="draft", delivery_date=date(2027, 3, 20),
    items=(ExpectedItem("NUT-M8", 100),),
)

NEWSLETTER_CASE = EvalCase(
    id="news", why="test", sender="news@example.example", subject="Sale", body="20% off",
    outcome="skipped",
)


@pytest.fixture()
def catalogue(db):
    from app.db.seed import seed
    seed(db)
    return db


def test_correct_result_passes_every_check(catalogue):
    result = run_case(catalogue, FakeExtractor(nut_order()), NUT_CASE)
    assert result.passed
    assert all(result.checks.values())


def test_wrong_quantity_is_reported(catalogue):
    wrong = nut_order(items=[ExtractedItem(raw_text="hex nut M8", quantity=90, unit="pcs")])
    result = run_case(catalogue, FakeExtractor(wrong), NUT_CASE)
    assert not result.passed
    assert result.checks["item_quantity"] is False
    assert result.checks["status"] is True
    assert any("quantity" in f for f in result.failures)


def test_wrong_status_is_reported(catalogue):
    wrong = nut_order(delivery_date=None)       # forces needs_review
    result = run_case(catalogue, FakeExtractor(wrong), NUT_CASE)
    assert result.checks["status"] is False
    assert result.checks["delivery_date"] is False


def test_wrong_product_is_reported(catalogue):
    wrong = nut_order(items=[ExtractedItem(raw_text="ball bearing 6204-2RS", quantity=100)])
    result = run_case(catalogue, FakeExtractor(wrong), NUT_CASE)
    assert result.checks["item_product"] is False


def test_skipped_email_that_is_skipped_passes(catalogue):
    not_an_order = ExtractedOrder(is_order_request=False)
    result = run_case(catalogue, FakeExtractor(not_an_order), NEWSLETTER_CASE)
    assert result.passed
    assert result.checks["no_order_created"] is True


def test_order_created_for_a_newsletter_is_reported(catalogue):
    result = run_case(catalogue, FakeExtractor(nut_order()), NEWSLETTER_CASE)
    assert not result.passed
    assert result.checks["outcome"] is False


def test_extraction_error_is_an_error_not_a_wrong_answer(catalogue):
    result = run_case(
        catalogue, FakeExtractor(error=ExtractionError("503")), NUT_CASE
    )
    assert result.error is not None
    assert "503" in result.error
    assert result.failures == []      # not reported as a wrong answer
    assert result.checks == {}        # nothing was judged
    assert not result.passed


def test_one_failing_case_does_not_stop_the_others(catalogue):
    results = run_all(catalogue, FakeExtractor(nut_order()), [NUT_CASE, NEWSLETTER_CASE])
    assert len(results) == 2
    assert results[0].passed
    assert not results[1].passed


def test_summary_counts_cases_and_checks(catalogue):
    wrong = nut_order(items=[ExtractedItem(raw_text="hex nut M8", quantity=90, unit="pcs")])
    results = [
        run_case(catalogue, FakeExtractor(nut_order()), NUT_CASE),
        run_case(catalogue, FakeExtractor(wrong), NUT_CASE),
    ]
    summary = summarize(results)
    assert summary["cases"] == 2
    assert summary["passed"] == 1
    assert summary["checks"]["item_quantity"] == (1, 2)
    assert summary["checks"]["status"] == (2, 2)


def test_report_shows_score_and_failure_details(catalogue):
    wrong = nut_order(items=[ExtractedItem(raw_text="hex nut M8", quantity=90, unit="pcs")])
    report = format_report([run_case(catalogue, FakeExtractor(wrong), NUT_CASE)])
    assert "[FAIL] nut" in report
    assert "Fully correct: 0 of 1 cases" in report
    assert "expected 100, got 90" in report

def make_clock():
    now = [0.0]
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    return now, sleeps, (lambda: now[0]), sleep


def call(paced):
    paced.extract(sender="a@test.example", subject="S", body="B", today=date(2026, 12, 9))


def test_paced_extractor_does_not_wait_before_the_first_call():
    now, sleeps, clock, sleep = make_clock()
    call(PacedExtractor(FakeExtractor(nut_order()), 4.5, clock, sleep))
    assert sleeps == []


def test_paced_extractor_waits_for_the_rest_of_the_interval():
    now, sleeps, clock, sleep = make_clock()
    paced = PacedExtractor(FakeExtractor(nut_order()), 4.5, clock, sleep)
    call(paced)
    now[0] += 1.0                      # the first call took one second
    call(paced)
    assert sleeps == [pytest.approx(3.5)]


def test_paced_extractor_skips_the_wait_when_enough_time_has_passed():
    now, sleeps, clock, sleep = make_clock()
    paced = PacedExtractor(FakeExtractor(nut_order()), 4.5, clock, sleep)
    call(paced)
    now[0] += 10.0
    call(paced)
    assert sleeps == []


def test_report_marks_errors_separately(catalogue):
    result = run_case(catalogue, FakeExtractor(error=ExtractionError("503")), NUT_CASE)
    report = format_report([result])
    assert "[ERROR] nut" in report
    assert "[FAIL]" not in report