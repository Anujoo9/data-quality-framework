"""Unit tests for NullPercentage. See tests/conftest.py for why SQLite is used."""

from __future__ import annotations

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table

from dqframework.checks.base import CheckStatus
from dqframework.checks.null_percentage import NullPercentage
from tests.conftest import create_and_seed


def _make_table() -> Table:
    metadata = MetaData()
    return Table(
        "users",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("email", String),
    )


def test_null_percentage_under_threshold_passes(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "email": "a@x.com"}, {"id": 2, "email": "b@x.com"}, {"id": 3, "email": None}]
    create_and_seed(sqlite_engine, table, rows)

    result = NullPercentage(sqlite_engine, table.name, column="email", max_percent=50).run()

    assert result.status is CheckStatus.PASS
    assert result.metric_value == pytest.approx(33.3333, abs=0.01)


def test_null_percentage_over_threshold_fails(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "email": None}, {"id": 2, "email": None}, {"id": 3, "email": "c@x.com"}]
    create_and_seed(sqlite_engine, table, rows)

    result = NullPercentage(sqlite_engine, table.name, column="email", max_percent=10).run()

    assert result.status is CheckStatus.FAIL
    assert result.details["null_count"] == 2
    assert result.details["total"] == 3


def test_null_percentage_empty_table_passes(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [])

    result = NullPercentage(sqlite_engine, table.name, column="email", max_percent=0).run()

    assert result.status is CheckStatus.PASS
    assert result.metric_value == 0.0


def test_null_percentage_all_null_fails(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [{"id": 1, "email": None}, {"id": 2, "email": None}])

    result = NullPercentage(sqlite_engine, table.name, column="email", max_percent=0).run()

    assert result.status is CheckStatus.FAIL
    assert result.metric_value == 100.0


def test_null_percentage_missing_column_errors(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [{"id": 1, "email": "a@x.com"}])

    result = NullPercentage(sqlite_engine, table.name, column="nonexistent", max_percent=0).run()

    assert result.status is CheckStatus.ERROR
