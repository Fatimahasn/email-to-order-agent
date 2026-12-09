from dataclasses import dataclass
from enum import Enum

from app.extraction.schemas import ExtractedOrder
from app.matching.result import MatchResult, MatchStatus


class OrderStatus(str, Enum):
    # The same four values the database CHECK constraint allows
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_REVIEW = "needs_review"


@dataclass(frozen=True)
class OrderDecision:
    status: OrderStatus
    reasons: tuple[str, ...]

    @property
    def review_reason(self) -> str | None:
        """All reasons as one readable text for orders.review_reason."""
        if not self.reasons:
            return None
        return "\n".join(f"- {reason}" for reason in self.reasons)


def decide_status(
    extracted: ExtractedOrder,
    problems: list[str],
    item_matches: list[MatchResult],
    *,
    customer_known: bool,
) -> OrderDecision:
    """Combine all signals into a status. Only 'draft' or 'needs_review' can come out.

    'approved' and 'rejected' are human decisions and are never returned here.
    """
    if len(item_matches) != len(extracted.items):
        raise ValueError(
            f"Expected one match result per item: "
            f"{len(extracted.items)} items, {len(item_matches)} results."
        )

    reasons: list[str] = []

    if not customer_known:
        reasons.append("The sender is not a known customer.")

    if extracted.should_flag_for_review:
        reasons.append(
            extracted.review_reason or "The extractor flagged this email for review."
        )

    reasons.extend(problems)

    for number, match in enumerate(item_matches, start=1):
        if match.status is not MatchStatus.MATCHED:
            reasons.append(f"Item {number}: {match.reason}")

    unique_reasons = tuple(dict.fromkeys(reasons))  # drop duplicates, keep order

    status = OrderStatus.NEEDS_REVIEW if unique_reasons else OrderStatus.DRAFT
    return OrderDecision(status=status, reasons=unique_reasons)