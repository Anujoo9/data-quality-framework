"""Unit tests for Uniqueness. See tests/conftest.py for why SQLite is used."""

from __future__ import annotations

from sqlalchemy import Column, Integer, MetaData, String, Table

from dqframework.checks.base import CheckStatus
from dqframework.checks.uniqueness import Uniqueness
from tests.conftest import create_and_seed


def _make_table() -> Table:
    metadata = MetaData()
    return Table(
        "accounts",
        metadata,
        Column("id", Integer),
        Column("region", String),
    )


def test_uniqueness_no_duplicates_passes(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "region": "us"}, {"id": 2, "region": "us"}, {"id": 3, "region": "eu"}]
    create_and_seed(sqlite_engine, table, rows)

    result = Uniqueness(sqlite_engine, table.name, columns="id").run()

    assert result.status is CheckStatus.PASS
    assert result.metric_value == 0


def test_uniqueness_single_column_duplicate_fails(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "region": "us"}, {"id": 1, "region": "us"}, {"id": 2, "region": "eu"}]
    create_and_seed(sqlite_engine, table, rows)

    result = Uniqueness(sqlite_engine, table.name, columns="id").run()

    assert result.status is CheckStatus.FAIL
    assert result.metric_value == 1
    assert result.details["columns"] == ["id"]


def test_uniqueness_composite_key_passes_when_combination_unique(sqlite_engine):
    table = _make_table()
    # id=1 repeats, but (id, region) as a pair is unique each time.
    rows = [{"id": 1, "region": "us"}, {"id": 1, "region": "eu"}]
    create_and_seed(sqlite_engine, table, rows)

    result = Uniqueness(sqlite_engine, table.name, columns=["id", "region"]).run()

    assert result.status is CheckStatus.PASS


def test_uniqueness_composite_key_duplicate_fails(sqlite_engine):
    table = _make_table()
    rows = [{"id": 1, "region": "us"}, {"id": 1, "region": "us"}]
    create_and_seed(sqlite_engine, table, rows)

    result = Uniqueness(sqlite_engine, table.name, columns=["id", "region"]).run()

    assert result.status is CheckStatus.FAIL
