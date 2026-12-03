from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

import pytest

from app.ingestion.parser import EmailParseError, parse_email, read_email_file

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "data" / "emails"


def build_raw(
    *,
    sender: str | None = "Buyer <buyer@test.example>",
    subject: str | None = "Order",
    body: str = "Please send 10 pcs hex nut M8.",
    message_id: str | None = "<abc@test.example>",
    date: str | None = "Thu, 26 Nov 2026 10:30:00 +0100",
) -> bytes:
    msg = EmailMessage()
    if sender:
        msg["From"] = sender
    msg["To"] = "orders@our-company.example"
    if subject is not None:
        msg["Subject"] = subject
    if message_id:
        msg["Message-ID"] = message_id
    if date:
        msg["Date"] = date
    msg.set_content(body)
    return msg.as_bytes()


def test_parses_basic_fields():
    parsed = parse_email(build_raw(), "x.eml")
    assert parsed.message_id == "<abc@test.example>"
    assert parsed.sender == "buyer@test.example"
    assert parsed.subject == "Order"
    assert parsed.body == "Please send 10 pcs hex nut M8."
    assert parsed.source_name == "x.eml"


def test_sender_is_lowercased_address_only():
    parsed = parse_email(build_raw(sender="Anna Buyer <Anna@Test.Example>"), "x.eml")
    assert parsed.sender == "anna@test.example"


def test_missing_sender_raises():
    with pytest.raises(EmailParseError):
        parse_email(build_raw(sender=None), "x.eml")


def test_missing_message_id_falls_back_to_hash():
    raw = build_raw(message_id=None)
    first = parse_email(raw, "x.eml")
    second = parse_email(raw, "x.eml")
    assert first.message_id.startswith("sha256-")
    assert first.message_id == second.message_id  # same email, same id


def test_different_emails_get_different_hash_ids():
    a = parse_email(build_raw(message_id=None, body="one"), "a.eml")
    b = parse_email(build_raw(message_id=None, body="two"), "b.eml")
    assert a.message_id != b.message_id


def test_received_at_is_timezone_aware():
    parsed = parse_email(build_raw(), "x.eml")
    assert parsed.received_at == datetime(2026, 11, 26, 9, 30, tzinfo=timezone.utc)


def test_invalid_date_becomes_none():
    raw = b"From: a@test.example\nMessage-ID: <x@test.example>\nDate: not a date\n\nHello"
    assert parse_email(raw, "x.eml").received_at is None


def test_missing_date_becomes_none():
    assert parse_email(build_raw(date=None), "x.eml").received_at is None


def test_plain_text_preferred_over_html():
    msg = EmailMessage()
    msg["From"] = "buyer@test.example"
    msg["Message-ID"] = "<alt@test.example>"
    msg.set_content("plain text")
    msg.add_alternative("<p>html text</p>", subtype="html")
    assert parse_email(msg.as_bytes(), "x.eml").body == "plain text"


def test_html_only_email_is_converted_to_text():
    msg = EmailMessage()
    msg["From"] = "buyer@test.example"
    msg["Message-ID"] = "<html@test.example>"
    msg.set_content(
        "<p>Hello <b>world</b></p><script>steal()</script>", subtype="html"
    )
    body = parse_email(msg.as_bytes(), "x.eml").body
    assert "Hello world" in body
    assert "steal()" not in body
    assert "<" not in body


def test_empty_body_gives_empty_string():
    assert parse_email(build_raw(body=""), "x.eml").body == ""


def test_non_ascii_text_survives():
    raw = build_raw(subject="Bestellung für Müller", body="Größe M8, 100 Stück")
    parsed = parse_email(raw, "x.eml")
    assert parsed.subject == "Bestellung für Müller"
    assert parsed.body == "Größe M8, 100 Stück"


def test_sample_files_all_parse():
    files = sorted(SAMPLE_DIR.glob("*.eml"))
    assert files, "no sample emails found in data/emails"
    for path in files:
        parsed = read_email_file(path)
        assert parsed.sender
        assert parsed.body