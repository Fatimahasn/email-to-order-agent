from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import Customer, Product

CUSTOMERS = [
    {"name": "Müller Maschinenbau GmbH", "email": "einkauf@mueller-maschinenbau.example", "language": "de"},
    {"name": "Alpine Tools Ltd", "email": "orders@alpinetools.example", "language": "en"},
    {"name": "Schneider Metallwaren", "email": "bestellung@schneider-metall.example", "language": "de"},
]

PRODUCTS = [
    {"sku": "SCR-M8-40", "name": "Hex screw M8 x 40 mm, zinc plated", "unit": "pcs", "unit_price": Decimal("0.12")},
    {"sku": "SCR-M8-50", "name": "Hex screw M8 x 50 mm, zinc plated", "unit": "pcs", "unit_price": Decimal("0.14")},
    {"sku": "NUT-M8", "name": "Hex nut M8, zinc plated", "unit": "pcs", "unit_price": Decimal("0.05")},
    {"sku": "BRG-6204", "name": "Ball bearing 6204-2RS", "unit": "pcs", "unit_price": Decimal("4.80")},
    {"sku": "BRG-6205", "name": "Ball bearing 6205-2RS", "unit": "pcs", "unit_price": Decimal("5.60")},
]


def seed(db: Session) -> None:
    """Insert demo data. Safe to run many times."""
    db.execute(
        insert(Customer).values(CUSTOMERS).on_conflict_do_nothing(index_elements=["email"])
    )
    db.execute(
        insert(Product).values(PRODUCTS).on_conflict_do_nothing(index_elements=["sku"])
    )
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as db:
        seed(db)
    print("Seed complete.")