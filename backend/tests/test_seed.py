from decimal import Decimal

from sqlalchemy import func, select

from app.db.seed import seed
from app.models import Customer, Product


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_seed_inserts_expected_rows(db):
    seed(db)
    assert count(db, Customer) == 3
    assert count(db, Product) == 5


def test_seed_is_idempotent(db):
    seed(db)
    seed(db)
    assert count(db, Customer) == 3
    assert count(db, Product) == 5


def test_seeded_price_is_exact_decimal(db):
    seed(db)
    nut = db.scalar(select(Product).where(Product.sku == "NUT-M8"))
    assert nut.unit_price == Decimal("0.05")