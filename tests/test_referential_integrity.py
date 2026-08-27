"""Unit tests for ReferentialIntegrity. See tests/conftest.py for why SQLite is used."""

from __future__ import annotations

from sqlalchemy import Column, Integer, MetaData, Table

from dqframework.checks.base import CheckStatus
from dqframework.checks.referential_integrity import ReferentialIntegrity
from tests.conftest import create_and_seed


def _make_tables() -> tuple[Table, Table]:
    metadata = MetaData()
    customers = Table(
        "customers", metadata, Column("customer_id", Integer, primary_key=True)
    )
    orders = Table(
        "orders",
        metadata,
        Column("order_id", Integer, primary_key=True),
        Column("customer_id", Integer),
    )
    return customers, orders


def test_referential_integrity_all_match_passes(sqlite_engine):
    customers, orders = _make_tables()
    create_and_seed(sqlite_engine, customers, [{"customer_id": 1}, {"customer_id": 2}])
    create_and_seed(sqlite_engine, orders, [{"order_id": 1, "customer_id": 1}, {"order_id": 2, "customer_id": 2}])

    result = ReferentialIntegrity(
        sqlite_engine, "orders", column="customer_id", ref_table="customers", ref_column="customer_id"
    ).run()

    assert result.status is CheckStatus.PASS
    assert result.metric_value == 0


def test_referential_integrity_orphan_fails(sqlite_engine):
    customers, orders = _make_tables()
    create_and_seed(sqlite_engine, customers, [{"customer_id": 1}])
    create_and_seed(
        sqlite_engine,
        orders,
        [{"order_id": 1, "customer_id": 1}, {"order_id": 2, "customer_id": 999}],
    )

    result = ReferentialIntegrity(
        sqlite_engine, "orders", column="customer_id", ref_table="customers", ref_column="customer_id"
    ).run()

    assert result.status is CheckStatus.FAIL
    assert result.metric_value == 1
    assert "999" in result.details["orphan_values"]


def test_referential_integrity_null_fk_is_not_an_orphan(sqlite_engine):
    customers, orders = _make_tables()
    create_and_seed(sqlite_engine, customers, [{"customer_id": 1}])
    create_and_seed(
        sqlite_engine,
        orders,
        [{"order_id": 1, "customer_id": 1}, {"order_id": 2, "customer_id": None}],
    )

    result = ReferentialIntegrity(
        sqlite_engine, "orders", column="customer_id", ref_table="customers", ref_column="customer_id"
    ).run()

    assert result.status is CheckStatus.PASS
