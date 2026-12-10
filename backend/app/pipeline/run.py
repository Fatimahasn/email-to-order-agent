import logging
from datetime import date

from sqlalchemy import select

from app.db.session import SessionLocal
from app.extraction.extractor import build_extractor
from app.ingestion.service import ingest_directory
from app.models import Order
from app.pipeline.service import process_pending


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("google_genai").setLevel(logging.WARNING)
    extractor = build_extractor()

    with SessionLocal() as db:
        ingestion = ingest_directory(db)
        print(
            f"ingested: {len(ingestion.new_ids)} new, "
            f"{ingestion.duplicates} duplicates, {len(ingestion.failed)} unreadable"
        )

        result = process_pending(db, extractor, date.today())
        summary = {outcome.value: n for outcome, n in result.counts.items()}
        print(f"pipeline: {summary or 'nothing to do'}, errors: {result.errors}")

        for order in db.scalars(select(Order).order_by(Order.id)):
            print("=" * 70)
            print(f"order {order.id}  [{order.status}]  delivery: {order.delivery_date}")
            for item in order.items:
                product = item.product.sku if item.product else "NO MATCH"
                print(f"  - {item.quantity} {item.unit or ''} '{item.raw_text}' -> {product}")
            if order.review_reason:
                print(order.review_reason)


if __name__ == "__main__":
    main()