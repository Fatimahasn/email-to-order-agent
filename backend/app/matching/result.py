from dataclasses import dataclass
from enum import Enum

from app.matching.retrieval import Candidate


class MatchStatus(str, Enum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class MatchResult:
    status: MatchStatus
    reason: str
    product: Candidate | None = None
    candidates: tuple[Candidate, ...] = ()