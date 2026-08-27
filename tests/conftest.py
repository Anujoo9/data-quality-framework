"""Shared pytest fixtures for dqframework's unit tests.

Why SQLite for unit-testing check *logic*
------------------------------------------
Every check in ``dqframework`` is built exclusively on SQLAlchemy Core
(:mod:`sqlalchemy.sql`) -- table reflection, ``select()``, ``func``,
joins, ``group_by``/``having`` -- with no dialect-specific SQL strings
anywhere. SQLAlchemy Core's whole purpose is to compile that same
expression tree to whatever dialect the engine speaks. That means the
*logic* under test here (does a null-percentage check correctly flag 30%
nulls against a 10% threshold? does the uniqueness check find the right
duplicate keys?) is dialect-independent, and an in-memory
``sqlite:///:memory:`` engine is a fast, dependency-free, fully
isolated way to exercise it -- no server to start, no network, no shared
state between tests, sub-millisecond per test.

What SQLite does NOT prove -- and why ``test_integration_postgres.py``
exists separately: real connection handling, Postgres/Snowflake-specific
type coercion (e.g. timezone-aware timestamps), and running against an
actual server process. That's the job of the Postgres integration tests,
which run the exact same :class:`~dqframework.runner.Runner` against a
real local Postgres database seeded by ``seed/create_sample_tables.py``.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, MetaData, Table, create_engine, insert


@pytest.fixture()
def sqlite_engine() -> Iterator[Engine]:
    """A fresh, isolated in-memory SQLite engine for a single test."""
    engine = create_engine("sqlite:///:memory:")
    yield engine
    engine.dispose()


def create_and_seed(engine: Engine, table: Table, rows: list[dict]) -> None:
    """Create ``table`` against ``engine`` and insert ``rows`` in one transaction."""
    metadata: MetaData = table.metadata
    metadata.create_all(engine, tables=[table])
    if rows:
        with engine.begin() as conn:
            conn.execute(insert(table), rows)
