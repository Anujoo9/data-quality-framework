"""Unit tests for AcceptedValues. See tests/conftest.py for why SQLite is used."""

from __future__ import annotations

from sqlalchemy import Column, Integer, MetaData, String, Table

from dqframework.checks.accepted_values import AcceptedValues
from dqframework.checks.base import CheckStatus
from tests.conftest import create_and_seed


def _make_table() -> Table:
    metadata = MetaData()
    return Table(
        "orders",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("status", String),
    )


def test_accepted_values_all_within_set_passes(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "status": "pending"}, {"id": 2, "status": "shipped"}]
    create_and_seed(sqlite_engine, table, rows)

    result = AcceptedValues(
        sqlite_engine, table.name, column="status", allowed_values=["pending", "shipped"]
    ).run()

    assert result.status is CheckStatus.PASS


def test_accepted_values_outside_set_fails(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "status": "pending"}, {"id": 2, "status": "archived"}]
    create_and_seed(sqlite_engine, table, rows)

    result = AcceptedValues(
        sqlite_engine, table.name, column="status", allowed_values=["pending", "shipped"]
    ).run()

    assert result.status is CheckStatus.FAIL
    assert result.metric_value == 1
    assert "archived" in result.details["offending_values"]


def test_accepted_values_null_allowed_by_default_passes(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "status": "pending"}, {"id": 2, "status": None}]
    create_and_seed(sqlite_engine, table, rows)

    result = AcceptedValues(
        sqlite_engine, table.name, column="status", allowed_values=["pending"]
    ).run()

    assert result.status is CheckStatus.PASS


def test_accepted_values_null_disallowed_fails(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "status": "pending"}, {"id": 2, "status": None}]
    create_and_seed(sqlite_engine, table, rows)

    result = AcceptedValues(
        sqlite_engine,
        table.name,
        column="status",
        allowed_values=["pending"],
        allow_null=False,
    ).run()

    assert result.status is CheckStatus.FAIL
