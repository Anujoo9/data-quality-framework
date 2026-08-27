"""Create and seed a small "mini warehouse" of sample tables for demoing dqframework.

Creates four tables -- ``customers``, ``orders``, ``order_items``, and
``products`` -- against the target database (defaults to the local
Postgres ``dq_framework`` database) and seeds them with data that
intentionally includes a realistic mix of quality problems, so that a
demo run of the checks in ``examples/checks.yaml`` produces a believable
mix of PASS and FAIL results rather than an all-green (and therefore
suspicious-looking) report.

Intentional problems seeded, by design:

* ``customers``: a handful of NULL emails; one duplicated ``customer_id``
  (a classic dedup-failure-during-load bug); an ``updated_at`` column that
  is uniformly ~5 days stale across every row, simulating a sync job that
  silently stopped running -- trips a table-wide freshness check.
* ``orders``: one row referencing a ``customer_id`` that does not exist in
  ``customers`` (an orphaned foreign key); one ``status`` value
  ("archived") outside the accepted enum; ``updated_at`` values that are
  recent (the orders load is healthy), so its freshness check PASSes --
  contrast with ``customers`` above.
* ``order_items``: seeded cleanly (used to demonstrate a PASSing table so
  the report isn't uniformly red either).
* ``products``: seeded cleanly, referenced by ``order_items``.

Run directly: ``python seed/create_sample_tables.py [--conn-string ...]``
Idempotent: drops and recreates the four tables each run.
"""

from __future__ import annotations

import argparse
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    insert,
)
from sqlalchemy.engine import Engine

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_CONN_STRING = "postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/dq_framework"


def build_schema(metadata: MetaData) -> dict[str, Table]:
    """Define the sample warehouse schema (no FK constraints -- intentional).

    Real warehouse tables loaded by ELT tools very often lack enforced FK
    constraints (for load performance, or because the loader can't
    guarantee dimension-before-fact ordering), which is precisely the gap
    that a check like :class:`~dqframework.checks.referential_integrity.ReferentialIntegrity`
    exists to cover. So these tables are defined without FKs on purpose.
    """
    customers = Table(
        "customers",
        metadata,
        Column("customer_id", Integer),
        Column("email", String(255)),
        Column("full_name", String(255)),
        Column("signup_date", DateTime(timezone=True)),
        Column("updated_at", DateTime(timezone=True)),
    )
    products = Table(
        "products",
        metadata,
        Column("product_id", Integer, primary_key=True),
        Column("sku", String(64)),
        Column("name", String(255)),
        Column("price", Float),
    )
    orders = Table(
        "orders",
        metadata,
        Column("order_id", Integer, primary_key=True),
        Column("customer_id", Integer),
        Column("status", String(32)),
        Column("updated_at", DateTime(timezone=True)),
    )
    order_items = Table(
        "order_items",
        metadata,
        Column("order_item_id", Integer, primary_key=True),
        Column("order_id", Integer),
        Column("product_id", Integer),
        Column("quantity", Integer),
    )
    return {
        "customers": customers,
        "products": products,
        "orders": orders,
        "order_items": order_items,
    }


def seed_data(engine: Engine, tables: dict[str, Table]) -> None:
    """Insert sample rows, including the intentional quality problems described above."""
    now = datetime.now(UTC)

    # updated_at is uniformly ~5 days stale across every customer row, simulating
    # a sync/CDC job that stopped writing to this table days ago (see module docstring).
    stale_sync_time = now - timedelta(days=5, hours=2)

    customers_rows = [
        {"customer_id": 1, "email": "alice@example.com", "full_name": "Alice Chen", "signup_date": now - timedelta(days=400), "updated_at": stale_sync_time},
        {"customer_id": 2, "email": "bob@example.com", "full_name": "Bob Singh", "signup_date": now - timedelta(days=300), "updated_at": stale_sync_time},
        {"customer_id": 3, "email": None, "full_name": "Carla Diaz", "signup_date": now - timedelta(days=250), "updated_at": stale_sync_time},  # NULL email #1
        {"customer_id": 4, "email": "dev@example.com", "full_name": "Devon Park", "signup_date": now - timedelta(days=200), "updated_at": stale_sync_time},
        {"customer_id": 5, "email": None, "full_name": "Elena Rossi", "signup_date": now - timedelta(days=150), "updated_at": stale_sync_time},  # NULL email #2
        {"customer_id": 6, "email": "farah@example.com", "full_name": "Farah Khan", "signup_date": now - timedelta(days=100), "updated_at": stale_sync_time},
        {"customer_id": 7, "email": "george@example.com", "full_name": "George Lee", "signup_date": now - timedelta(days=90), "updated_at": stale_sync_time},
        {"customer_id": 8, "email": None, "full_name": "Hana Suzuki", "signup_date": now - timedelta(days=60), "updated_at": stale_sync_time},  # NULL email #3
        {"customer_id": 9, "email": "iris@example.com", "full_name": "Iris Novak", "signup_date": now - timedelta(days=30), "updated_at": stale_sync_time},
        {"customer_id": 10, "email": "jamal@example.com", "full_name": "Jamal White", "signup_date": now - timedelta(days=10), "updated_at": stale_sync_time},
        # Intentional duplicate customer_id (should trip the uniqueness check).
        {"customer_id": 10, "email": "jamal.duplicate@example.com", "full_name": "Jamal White (dup)", "signup_date": now - timedelta(days=1), "updated_at": stale_sync_time},
    ]

    products_rows = [
        {"product_id": 1, "sku": "WIDGET-A", "name": "Widget A", "price": 9.99},
        {"product_id": 2, "sku": "WIDGET-B", "name": "Widget B", "price": 14.99},
        {"product_id": 3, "sku": "GADGET-X", "name": "Gadget X", "price": 29.99},
        {"product_id": 4, "sku": "GADGET-Y", "name": "Gadget Y", "price": 49.99},
        {"product_id": 5, "sku": "GIZMO-Z", "name": "Gizmo Z", "price": 19.99},
    ]

    # orders.updated_at: all recent EXCEPT the most recent logical order, whose
    # updated_at is made deliberately stale -- simulates a sync job that
    # stopped updating a specific row/partition rather than the whole table.
    orders_rows = [
        {"order_id": 1, "customer_id": 1, "status": "shipped", "updated_at": now - timedelta(hours=2)},
        {"order_id": 2, "customer_id": 2, "status": "pending", "updated_at": now - timedelta(hours=5)},
        {"order_id": 3, "customer_id": 3, "status": "delivered", "updated_at": now - timedelta(hours=1)},
        {"order_id": 4, "customer_id": 4, "status": "pending", "updated_at": now - timedelta(hours=3)},
        {"order_id": 5, "customer_id": 5, "status": "shipped", "updated_at": now - timedelta(hours=6)},
        {"order_id": 6, "customer_id": 6, "status": "delivered", "updated_at": now - timedelta(hours=4)},
        {"order_id": 7, "customer_id": 7, "status": "cancelled", "updated_at": now - timedelta(hours=8)},
        {"order_id": 8, "customer_id": 8, "status": "pending", "updated_at": now - timedelta(hours=2)},
        # Orphaned FK: customer_id 999 does not exist in customers.
        {"order_id": 9, "customer_id": 999, "status": "shipped", "updated_at": now - timedelta(hours=1)},
        # Value outside the accepted status enum.
        {"order_id": 10, "customer_id": 9, "status": "archived", "updated_at": now - timedelta(hours=3)},
        # Deliberately stale row -- last touched 3 days ago, well past a
        # same-day freshness SLA, simulating a sync job that stalled.
        {"order_id": 11, "customer_id": 10, "status": "pending", "updated_at": now - timedelta(days=3)},
    ]

    order_items_rows = [
        {"order_item_id": 1, "order_id": 1, "product_id": 1, "quantity": 2},
        {"order_item_id": 2, "order_id": 1, "product_id": 3, "quantity": 1},
        {"order_item_id": 3, "order_id": 2, "product_id": 2, "quantity": 5},
        {"order_item_id": 4, "order_id": 3, "product_id": 4, "quantity": 1},
        {"order_item_id": 5, "order_id": 4, "product_id": 5, "quantity": 3},
        {"order_item_id": 6, "order_id": 5, "product_id": 1, "quantity": 1},
        {"order_item_id": 7, "order_id": 6, "product_id": 2, "quantity": 2},
        {"order_item_id": 8, "order_id": 7, "product_id": 3, "quantity": 1},
        {"order_item_id": 9, "order_id": 8, "product_id": 4, "quantity": 4},
        {"order_item_id": 10, "order_id": 10, "product_id": 5, "quantity": 2},
        {"order_item_id": 11, "order_id": 11, "product_id": 1, "quantity": 1},
    ]

    with engine.begin() as conn:
        conn.execute(insert(tables["customers"]), customers_rows)
        conn.execute(insert(tables["products"]), products_rows)
        conn.execute(insert(tables["orders"]), orders_rows)
        conn.execute(insert(tables["order_items"]), order_items_rows)

    logger.info(
        "Seeded %d customers, %d products, %d orders, %d order_items",
        len(customers_rows),
        len(products_rows),
        len(orders_rows),
        len(order_items_rows),
    )


def main(conn_string: str) -> None:
    engine = create_engine(conn_string)
    metadata = MetaData()
    tables = build_schema(metadata)

    logger.info("Dropping and recreating sample tables at %s", conn_string.split("@")[-1])
    metadata.drop_all(engine, checkfirst=True)
    metadata.create_all(engine)

    seed_data(engine, tables)
    logger.info("Done. Sample warehouse ready with intentional data quality issues.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--conn-string",
        default=DEFAULT_CONN_STRING,
        help=f"SQLAlchemy connection string (default: {DEFAULT_CONN_STRING})",
    )
    args = parser.parse_args()
    main(args.conn_string)
