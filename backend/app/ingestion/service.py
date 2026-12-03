import logging
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ingestion.parser import EmailParseError, ParsedEmail, read_email_file
from app.models import InboundEmail

logger = logging.getLogger(__name__)

# backend/data/emails
DEFAULT_EMAIL_DIR = Path(__file__).resolve().parents[2] / "data" / "emails"


@dataclass
class IngestionResult:
    new_ids: list[int] = field(default_factory=list)
    duplicates: int = 0
    failed: list[str] = field(default_factory=list)


def save_email(db: Session, email: ParsedEmail) -> int | None:
    """Insert one email. Returns the new row id, or None if it was already stored."""
    values = {
        "message_id": email.message_id,
        "sender": email.sender,
        "subject": email.subject,
        "body": email.body,
    }
    # Only set received_at if the email had a valid Date header;
    # otherwise the database default (now()) applies.
    if email.received_at is not None:
        values["received_at"] = email.received_at

    stmt = (
        insert(InboundEmail)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["message_id"])
        .returning(InboundEmail.id)
    )
    return db.execute(stmt).scalar_one_or_none()


def ingest_directory(db: Session, directory: Path = DEFAULT_EMAIL_DIR) -> IngestionResult:
    """Save every new .eml file in a directory. Safe to run many times."""
    result = IngestionResult()

    for path in sorted(directory.glob("*.eml")):
        try:
            email = read_email_file(path)
        except (EmailParseError, OSError) as exc:
            logger.warning("skipped %s: %s", path.name, exc)
            result.failed.append(path.name)
            continue

        new_id = save_email(db, email)
        if new_id is None:
            result.duplicates += 1
        else:
            result.new_ids.append(new_id)

    db.commit()
    return result


if __name__ == "__main__":
    from app.db.session import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with SessionLocal() as session:
        outcome = ingest_directory(session)
    print(
        f"new: {len(outcome.new_ids)}, "
        f"duplicates: {outcome.duplicates}, "
        f"failed: {len(outcome.failed)}"
    )