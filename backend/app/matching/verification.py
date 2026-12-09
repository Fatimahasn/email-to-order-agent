import re
from decimal import Decimal

# "200 pcs", "3 boxes": a quantity, not a product specification
_QUANTITY_PHRASE = re.compile(
    r"\b\d+\s*(?:pcs|pc|pieces|piece|units|unit|boxes|box)\b", re.IGNORECASE
)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _normalise(raw: str) -> str:
    """'50.0' and '50' are the same number."""
    return format(Decimal(raw).normalize(), "f")


def extract_numbers(text: str) -> set[str]:
    """All numbers in a text as normalised strings, ignoring quantity phrases."""
    cleaned = _QUANTITY_PHRASE.sub(" ", text)
    return {_normalise(match) for match in _NUMBER.findall(cleaned)}


def missing_numbers(description: str, product_name: str) -> set[str]:
    """Numbers the customer wrote that do NOT appear in the product name.

    An empty set means every number the customer mentioned is accounted for.
    """
    return extract_numbers(description) - extract_numbers(product_name)