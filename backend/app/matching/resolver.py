from app.matching.result import MatchResult, MatchStatus
from app.matching.retrieval import Candidate
from app.matching.verification import missing_numbers

# Two candidates closer than this count as tied. Measured scores: a clear
# winner led by 0.59, a hopeless tie by 0.00 (see the Phase 4 notes).
TIE_MARGIN = 0.10


def resolve(description: str, candidates: list[Candidate]) -> MatchResult:
    """Turn ranked candidates into a decision. Pure function: no database."""
    if not candidates:
        return MatchResult(
            MatchStatus.NOT_FOUND,
            f"No catalogue product resembles '{description}'.",
        )

    survivors: list[Candidate] = []
    rejections: list[str] = []
    for candidate in candidates:
        missing = missing_numbers(description, candidate.name)
        if missing:
            rejections.append(f"{candidate.sku} does not contain {', '.join(sorted(missing))}")
        else:
            survivors.append(candidate)

    if not survivors:
        return MatchResult(
            MatchStatus.NOT_FOUND,
            f"Similar products exist, but their numbers differ from '{description}': "
            + "; ".join(rejections) + ".",
        )

    best = survivors[0]
    close = tuple(c for c in survivors if best.score - c.score < TIE_MARGIN)

    if len(close) == 1:
        return MatchResult(
            MatchStatus.MATCHED,
            f"'{description}' matches {best.sku} ({best.name}).",
            product=best,
            candidates=tuple(survivors),
        )

    skus = ", ".join(c.sku for c in close)
    return MatchResult(
        MatchStatus.AMBIGUOUS,
        f"'{description}' fits several products equally well: {skus}. "
        "Ask the customer which one they mean.",
        candidates=close,
    )