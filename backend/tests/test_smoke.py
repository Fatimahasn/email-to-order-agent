from sqlalchemy import inspect, text


def test_migrations_created_all_tables(engine):
    names = set(inspect(engine).get_table_names())
    assert {"customers", "products", "inbound_emails", "orders", "order_items"} <= names


def test_pg_trgm_is_available(db):
    score = db.scalar(text("SELECT similarity('hex nut', 'hex nut')"))
    assert score == 1