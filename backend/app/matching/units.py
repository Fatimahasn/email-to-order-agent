from app.extraction.schemas import ExtractedOrder
from app.matching.result import MatchResult, MatchStatus

_PIECE_WORDS = {"pcs", "pc", "piece", "pieces", "unit", "units", "ea", "each"}


def _canonical(unit: str) -> str:
    cleaned = unit.strip().lower().rstrip(".")
    return "pcs" if cleaned in _PIECE_WORDS else cleaned


def units_compatible(customer_unit: str | None, product_unit: str) -> bool:
    """No unit stated means nothing to contradict."""
    if customer_unit is None or not customer_unit.strip():
        return True
    return _canonical(customer_unit) == _canonical(product_unit)


def unit_problems(extracted: ExtractedOrder, matches: list[MatchResult]) -> list[str]:
    """One problem per matched item whose unit contradicts the catalogue."""
    problems = []
    for number, (item, match) in enumerate(zip(extracted.items, matches), start=1):
        if match.status is not MatchStatus.MATCHED or match.product is None:
            continue
        if not units_compatible(item.unit, match.product.unit):
            problems.append(
                f"Item {number}: the customer asked in '{item.unit}', but "
                f"{match.product.sku} is sold per '{match.product.unit}'."
            )
    return problems