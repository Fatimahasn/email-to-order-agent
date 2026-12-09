from sqlalchemy.orm import Session

from app.matching.resolver import resolve
from app.matching.result import MatchResult
from app.matching.retrieval import find_candidates


def match_description(db: Session, description: str) -> MatchResult:
    """Find candidates, check their numbers, and decide."""
    return resolve(description, find_candidates(db, description))