"""Integration tests against a real local Postgres database.

Unlike the SQLite-based unit tests (see tests/conftest.py), these tests
prove the full stack -- table reflection, generated SQL, and result
handling -- actually works against a real server process, not just an
in-process SQLite file. They seed the same "mini warehouse" used in the
README's sample output (via ``seed.create_sample_tables``) and then run
the exact same :class:`~dqframework.runner.Runner` and
:data:`examples/checks.yaml` config used in the demo, asserting the
expected mix of pass/fail results.

Connection string defaults to the local sandbox Postgres instance
described in the README; override with the ``DQ_TEST_POSTGRES_CONN_STRING``
environment variable. If no Postgres server is reachable, these tests are
skipped rather than failed, so `pytest -v` still runs cleanly on a machine
without Postgres available (e.g. a minimal CI runner using only the SQLite
unit tests).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from dqframework.checks.base import CheckStatus
from dqframework.runner import Runner, load_config
from seed.create_sample_tables import main as seed_main

CONN_STRING = os.environ.get(
    "DQ_TEST_POSTGRES_CONN_STRING",
    "postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/dq_framework",
)
CONFIG_PATH = Path(__file__).resolve().parents[1] / "examples" / "checks.yaml"


def _postgres_available() -> bool:
    try:
        engine = create_engine(CONN_STRING)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except OperationalError:
        return False


pytestmark = pytest.mark.skipif(
    not _postgres_available(),
    reason=f"No Postgres server reachable at {CONN_STRING!r}; skipping integration tests.",
)


@pytest.fixture(scope="module")
def seeded_engine():
    """Seed the sample warehouse once for this module, then hand back an engine."""
    seed_main(CONN_STRING)
    engine = create_engine(CONN_STRING)
    yield engine
    engine.dispose()


def test_seed_script_creates_expected_row_counts(seeded_engine):
    with seeded_engine.connect() as conn:
        customers = conn.execute(text("SELECT count(*) FROM customers")).scalar_one()
        orders = conn.execute(text("SELECT count(*) FROM orders")).scalar_one()
        order_items = conn.execute(text("SELECT count(*) FROM order_items")).scalar_one()
        products = conn.execute(text("SELECT count(*) FROM products")).scalar_one()

    assert customers == 11  # includes 1 intentional duplicate customer_id
    assert orders == 11
    assert order_items == 11
    assert products == 5


def test_runner_against_real_postgres_produces_expected_pass_fail_mix(seeded_engine):
    tables_config = load_config(CONFIG_PATH)
    summary = Runner(seeded_engine, tables_config).run()

    # No check should ERROR against a correctly-seeded, correctly-shaped schema.
    assert summary.errored == 0
    # The seeded data is designed to produce a believable mix, not all-green.
    assert summary.failed > 0
    assert summary.passed > 0
    assert summary.ok is False

    by_name = {r.check_name: r for r in summary.results}

    # Known-bad, by design (see seed/create_sample_tables.py docstring):
    assert by_name["null_percentage:customers"].status is CheckStatus.FAIL
    assert by_name["uniqueness:customers"].status is CheckStatus.FAIL
    assert by_name["freshness:customers"].status is CheckStatus.FAIL
    assert by_name["accepted_values:orders"].status is CheckStatus.FAIL
    assert by_name["referential_integrity:orders"].status is CheckStatus.FAIL

    # Known-good, by design:
    assert by_name["row_count_threshold:customers"].status is CheckStatus.PASS
    assert by_name["row_count_threshold:orders"].status is CheckStatus.PASS
    assert by_name["freshness:orders"].status is CheckStatus.PASS
    assert by_name["uniqueness:products"].status is CheckStatus.PASS


def test_referential_integrity_finds_the_seeded_orphan(seeded_engine):
    from dqframework.checks.referential_integrity import ReferentialIntegrity

    result = ReferentialIntegrity(
        seeded_engine,
        "orders",
        column="customer_id",
        ref_table="customers",
        ref_column="customer_id",
    ).run()

    assert result.status is CheckStatus.FAIL
    assert result.metric_value == 1
    assert "999" in result.details["orphan_values"]
