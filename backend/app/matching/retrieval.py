from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Product

# Chosen from measured scores (see the Phase 4 notes): unrelated products
# score below 0.35, real matches score 0.7 or more.
MIN_SCORE = 0.5
MAX_CANDIDATES = 5


@dataclass(frozen=True)
class Candidate:
    product_id: int
    sku: str
    name: str
    score: float


def find_candidates(
    db: Session,
    description: str,
    *,
    min_score: float = MIN_SCORE,
    limit: int = MAX_CANDIDATES,
) -> list[Candidate]:
    """Catalogue products that resemble the customer's text, best first.

    This only RANKS candidates. It cannot tell 'M8 x 40' from 'M8 x 50',
    so the result must be checked before anyone trusts the top entry.
    """
    query = description.strip()
    if not query:
        return []

    score = func.word_similarity(query, Product.name).label("score")
    rows = db.execute(
        select(Product.id, Product.sku, Product.name, score)
        .where(score >= min_score)
        .order_by(score.desc(), Product.sku)
        .limit(limit)
    ).all()

    return [Candidate(row.id, row.sku, row.name, float(row.score)) for row in rows]