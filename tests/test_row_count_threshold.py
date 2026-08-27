"""Unit tests for RowCountThreshold. See tests/conftest.py for why SQLite is used."""

from __future__ import annotations

from sqlalchemy import Column, Integer, MetaData, Table

from dqframework.checks.base import CheckStatus
from dqframework.checks.row_count_threshold import RowCountThreshold
from tests.conftest import create_and_seed


def _make_table(name: str = "widgets") -> Table:
    metadata = MetaData()
    return Table(name, metadata, Column("id", Integer, primary_key=True))


def test_row_count_within_bounds_passes(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [{"id": i} for i in range(5)])

    result = RowCountThreshold(sqlite_engine, table.name, min_rows=1, max_rows=10).run()

    assert result.status is CheckStatus.PASS
    assert result.metric_value == 5


def test_row_count_below_min_fails(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [{"id": 1}])

    result = RowCountThreshold(sqlite_engine, table.name, min_rows=5, max_rows=10).run()

    assert result.status is CheckStatus.FAIL
    assert "< min" in result.message


def test_row_count_above_max_fails(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [{"id": i} for i in range(20)])

    result = RowCountThreshold(sqlite_engine, table.name, min_rows=1, max_rows=10).run()

    assert result.status is CheckStatus.FAIL
    assert "> max" in result.message


def test_row_count_zero_rows_below_min_fails(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [])

    result = RowCountThreshold(sqlite_engine, table.name, min_rows=1, max_rows=None).run()

    assert result.status is CheckStatus.FAIL
    assert result.metric_value == 0


def test_row_count_missing_table_errors(sqlite_engine):
    result = RowCountThreshold(sqlite_engine, "does_not_exist", min_rows=1, max_rows=10).run()

    assert result.status is CheckStatus.ERROR
