from pathlib import Path

from sqlalchemy import func, select

from app.ingestion.service import DEFAULT_EMAIL_DIR, ingest_directory
from app.models import InboundEmail


def write_eml(
    directory: Path,
    name: str,
    message_id: str = "<a@test.example>",
    sender: str | None = "Buyer <buyer@test.example>",
    body: str = "Please send 10 pcs hex nut M8.",
) -> Path:
    lines = []
    if sender:
        lines.append(f"From: {sender}")
    lines += [
        "To: orders@our-company.example",
        "Subject: Order",
        f"Message-ID: {message_id}",
        "Date: Thu, 26 Nov 2026 10:30:00 +0100",
        "Content-Type: text/plain; charset=utf-8",
        "",
        body,
    ]
    path = directory / name
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def email_count(db) -> int:
    return db.scalar(select(func.count()).select_from(InboundEmail))


def test_new_emails_are_saved(db, tmp_path):
    write_eml(tmp_path, "1.eml", message_id="<1@test.example>")
    write_eml(tmp_path, "2.eml", message_id="<2@test.example>")

    result = ingest_directory(db, tmp_path)

    assert len(result.new_ids) == 2
    assert result.duplicates == 0
    assert result.failed == []
    assert email_count(db) == 2


def test_running_twice_creates_no_duplicates(db, tmp_path):
    write_eml(tmp_path, "1.eml", message_id="<1@test.example>")
    write_eml(tmp_path, "2.eml", message_id="<2@test.example>")

    ingest_directory(db, tmp_path)
    second = ingest_directory(db, tmp_path)

    assert second.new_ids == []
    assert second.duplicates == 2
    assert email_count(db) == 2


def test_same_message_id_in_two_files_is_stored_once(db, tmp_path):
    write_eml(tmp_path, "1.eml", message_id="<same@test.example>")
    write_eml(tmp_path, "2.eml", message_id="<same@test.example>")

    result = ingest_directory(db, tmp_path)

    assert len(result.new_ids) == 1
    assert result.duplicates == 1
    assert email_count(db) == 1


def test_bad_email_is_skipped_and_others_are_saved(db, tmp_path):
    write_eml(tmp_path, "good.eml", message_id="<good@test.example>")
    write_eml(tmp_path, "bad.eml", message_id="<bad@test.example>", sender=None)

    result = ingest_directory(db, tmp_path)

    assert result.failed == ["bad.eml"]
    assert len(result.new_ids) == 1
    assert email_count(db) == 1


def test_files_that_are_not_eml_are_ignored(db, tmp_path):
    write_eml(tmp_path, "1.eml", message_id="<1@test.example>")
    (tmp_path / "notes.txt").write_text("not an email", encoding="utf-8")

    result = ingest_directory(db, tmp_path)

    assert len(result.new_ids) == 1
    assert result.failed == []


def test_empty_directory_is_fine(db, tmp_path):
    result = ingest_directory(db, tmp_path)

    assert result.new_ids == []
    assert result.duplicates == 0
    assert result.failed == []


def test_stored_fields_are_correct(db, tmp_path):
    write_eml(tmp_path, "1.eml", message_id="<1@test.example>", sender="Anna <Anna@Test.Example>")

    ingest_directory(db, tmp_path)

    row = db.scalar(select(InboundEmail))
    assert row.message_id == "<1@test.example>"
    assert row.sender == "anna@test.example"
    assert row.subject == "Order"
    assert row.body == "Please send 10 pcs hex nut M8."
    assert row.received_at.isoformat().startswith("2026-11-26T09:30")


def test_sample_emails_are_ingested(db):
    result = ingest_directory(db, DEFAULT_EMAIL_DIR)

    assert result.failed == []
    assert len(result.new_ids) == 5