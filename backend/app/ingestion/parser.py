import hashlib
from dataclasses import dataclass
from datetime import datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path


class EmailParseError(ValueError):
    """The raw email cannot be turned into a usable record."""


@dataclass(frozen=True)
class ParsedEmail:
    message_id: str
    sender: str
    subject: str
    body: str
    received_at: datetime | None
    source_name: str


class _TextExtractor(HTMLParser):
    """Collects the visible text of an HTML document."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip = True
        elif tag in ("br", "p", "div", "li", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = False

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    lines = [line.strip() for line in "".join(extractor.parts).splitlines()]
    return "\n".join(line for line in lines if line)


def _extract_body(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = part.get_content()
    if part.get_content_type() == "text/html":
        content = html_to_text(content)
    return content.strip()


def parse_email(raw: bytes, source_name: str) -> ParsedEmail:
    """Turn raw RFC 822 bytes into a ParsedEmail. Raises EmailParseError if unusable."""
    msg = BytesParser(policy=policy.default).parsebytes(raw)

    _, sender = parseaddr(str(msg.get("From", "")))
    if not sender:
        raise EmailParseError(f"{source_name}: email has no sender address")

    # Fall back to a hash of the content if the email has no Message-ID
    message_id = str(msg.get("Message-ID") or "").strip()
    if not message_id:
        message_id = "sha256-" + hashlib.sha256(raw).hexdigest()

    received_at = None
    if msg.get("Date"):
        try:
            received_at = parsedate_to_datetime(str(msg["Date"]))
        except (TypeError, ValueError):
            received_at = None

    return ParsedEmail(
        message_id=message_id,
        sender=sender.lower(),
        subject=str(msg.get("Subject", "")),
        body=_extract_body(msg),
        received_at=received_at,
        source_name=source_name,
    )


def read_email_file(path: Path) -> ParsedEmail:
    return parse_email(path.read_bytes(), source_name=path.name)