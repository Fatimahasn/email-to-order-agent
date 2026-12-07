from datetime import date

from sqlalchemy import select

from app.db.session import SessionLocal
from app.extraction.extractor import ExtractionError, build_extractor
from app.extraction.validation import validate_extraction
from app.models import InboundEmail


def main() -> None:
    extractor = build_extractor()
    today = date.today()

    with SessionLocal() as db:
        emails = db.scalars(select(InboundEmail).order_by(InboundEmail.id)).all()

        for row in emails:
            print("=" * 70)
            print(f"[{row.id}] {row.subject}  ({row.sender})")
            try:
                order = extractor.extract(
                    sender=row.sender, subject=row.subject, body=row.body, today=today
                )
            except ExtractionError as exc:
                print("EXTRACTION FAILED:", exc)
                continue
            print(order.model_dump_json(indent=2))
            problems = validate_extraction(order, today)
            print("PROBLEMS:", problems or "none")


if __name__ == "__main__":
    main()