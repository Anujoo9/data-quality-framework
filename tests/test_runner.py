"""Unit tests for the config loader and Runner. Uses SQLite (see tests/conftest.py)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table

from dqframework.checks.base import CheckStatus
from dqframework.runner import ConfigError, Runner, load_config
from tests.conftest import create_and_seed


def _seed_customers(engine) -> None:
    metadata = MetaData()
    table = Table(
        "customers",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("email", String),
    )
    create_and_seed(
        engine,
        table,
        [{"id": 1, "email": "a@x.com"}, {"id": 2, "email": None}, {"id": 3, "email": "c@x.com"}],
    )


def test_load_config_valid(tmp_path: Path):
    config_text = """
tables:
  - name: customers
    checks:
      - type: row_count_threshold
        params: {min_rows: 1, max_rows: 100}
"""
    config_file = tmp_path / "checks.yaml"
    config_file.write_text(config_text)

    tables = load_config(config_file)

    assert len(tables) == 1
    assert tables[0]["name"] == "customers"


def test_load_config_missing_tables_key_raises(tmp_path: Path):
    config_file = tmp_path / "bad.yaml"
    config_file.write_text("not_tables: []")

    with pytest.raises(ConfigError):
        load_config(config_file)


def test_load_config_unknown_check_type_raises(tmp_path: Path):
    config_file = tmp_path / "bad.yaml"
    config_file.write_text(
        """
tables:
  - name: customers
    checks:
      - type: totally_made_up_check
        params: {}
"""
    )

    with pytest.raises(ConfigError):
        load_config(config_file)


def test_runner_executes_all_configured_checks(sqlite_engine):
    _seed_customers(sqlite_engine)
    tables_config = [
        {
            "name": "customers",
            "checks": [
                {"type": "row_count_threshold", "params": {"min_rows": 1, "max_rows": 10}},
                {"type": "null_percentage", "params": {"column": "email", "max_percent": 10}},
            ],
        }
    ]

    summary = Runner(sqlite_engine, tables_config).run()

    assert summary.total == 2
    assert summary.passed == 1  # row count passes
    assert summary.failed == 1  # 1/3 nulls (33%) exceeds 10%
    assert summary.ok is False


def test_runner_all_pass_summary_ok(sqlite_engine):
    _seed_customers(sqlite_engine)
    tables_config = [
        {
            "name": "customers",
            "checks": [{"type": "row_count_threshold", "params": {"min_rows": 1, "max_rows": 10}}],
        }
    ]

    summary = Runner(sqlite_engine, tables_config).run()

    assert summary.ok is True
    assert summary.results[0].status is CheckStatus.PASS


def test_runner_isolates_bad_table_as_error(sqlite_engine):
    tables_config = [
        {
            "name": "this_table_does_not_exist",
            "checks": [{"type": "row_count_threshold", "params": {"min_rows": 1, "max_rows": 10}}],
        }
    ]

    summary = Runner(sqlite_engine, tables_config).run()

    assert summary.total == 1
    assert summary.errored == 1
    assert summary.ok is False
