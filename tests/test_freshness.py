"""Unit tests for Freshness. See tests/conftest.py for why SQLite is used."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import Column, DateTime, Integer, MetaData, Table

from dqframework.checks.base import CheckStatus
from dqframework.checks.freshness import Freshness
from tests.conftest import create_and_seed


def _make_table() -> Table:
    metadata = MetaData()
    return Table(
        "events",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("updated_at", DateTime(timezone=True)),
    )


def test_freshness_recent_data_passes(sqlite_engine):
    table = _make_table()
    now = datetime.now(UTC)
    rows = [{"id": 1, "updated_at": now - timedelta(minutes=5)}]
    create_and_seed(sqlite_engine, table, rows)

    result = Freshness(
        sqlite_engine, table.name, timestamp_column="updated_at", max_staleness_minutes=30
    ).run()

    assert result.status is CheckStatus.PASS


def test_freshness_stale_data_fails(sqlite_engine):
    table = _make_table()
    now = datetime.now(UTC)
    rows = [{"id": 1, "updated_at": now - timedelta(days=5)}]
    create_and_seed(sqlite_engine, table, rows)

    result = Freshness(
        sqlite_engine, table.name, timestamp_column="updated_at", max_staleness_minutes=60
    ).run()

    assert result.status is CheckStatus.FAIL
    assert result.metric_value > 60


def test_freshness_uses_most_recent_row(sqlite_engine):
    table = _make_table()
    now = datetime.now(UTC)
    rows = [
        {"id": 1, "updated_at": now - timedelta(days=10)},
        {"id": 2, "updated_at": now - timedelta(minutes=1)},
    ]
    create_and_seed(sqlite_engine, table, rows)

    result = Freshness(
        sqlite_engine, table.name, timestamp_column="updated_at", max_staleness_minutes=30
    ).run()

    # Freshness looks at MAX(updated_at) -- the most recent row saves the check
    # even though an older row exists.
    assert result.status is CheckStatus.PASS


def test_freshness_no_rows_fails(sqlite_engine):
    table = _make_table()
    create_and_seed(sqlite_engine, table, [])

    result = Freshness(
        sqlite_engine, table.name, timestamp_column="updated_at", max_staleness_minutes=30
    ).run()

    assert result.status is CheckStatus.FAIL
    assert "No non-null values" in result.message
