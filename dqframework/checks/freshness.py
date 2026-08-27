"""Freshness (staleness) check.

Generated SQL (via SQLAlchemy Core, roughly)::

    SELECT max(<timestamp_column>) AS most_recent
    FROM <table>

A single scalar aggregate query. Staleness is computed in Python as
``now (UTC) - most_recent``, compared against ``max_staleness_minutes``.
Doing the "now" comparison in Python (rather than a DB-side ``now()``)
keeps the check's notion of "now" consistent regardless of the target
database's server timezone configuration, at the cost of one extra round
trip's worth of clock skew, which is negligible for freshness SLAs
measured in minutes/hours.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import MetaData, Table, func, select

from dqframework.checks.base import Check, CheckResult, CheckStatus

logger = logging.getLogger(__name__)


class Freshness(Check):
    """Fails if the most recent value in a timestamp column is too old.

    Parameters
    ----------
    timestamp_column:
        Name of the timestamp/datetime column to check (e.g. ``updated_at``).
    max_staleness_minutes:
        Maximum allowed age, in minutes, of the most recent row.

    Typical use: catch an upstream load or sync job that silently stopped
    running -- the classic "table looks fine, it's just not being updated
    anymore" failure mode.
    """

    check_type = "freshness"

    def run(self) -> CheckResult:
        column: str = self.params["timestamp_column"]
        max_staleness_minutes: float = float(self.params["max_staleness_minutes"])
        threshold_desc = f"max_staleness_minutes={max_staleness_minutes}"

        try:
            metadata = MetaData()
            table = Table(self.table, metadata, autoload_with=self.engine)
            query = select(func.max(table.c[column]).label("most_recent")).select_from(table)

            with self.engine.connect() as conn:
                most_recent = conn.execute(query).scalar_one_or_none()
        except Exception as exc:  # noqa: BLE001
            logger.exception("freshness failed for %s.%s", self.table, column)
            return CheckResult(
                check_name=self._name(),
                table=self.table,
                status=CheckStatus.ERROR,
                metric_value=None,
                threshold=threshold_desc,
                message=f"Could not execute freshness check: {exc}",
            )

        if most_recent is None:
            return CheckResult(
                check_name=self._name(),
                table=self.table,
                status=CheckStatus.FAIL,
                metric_value=None,
                threshold=threshold_desc,
                message=f"No non-null values found in '{column}'; cannot determine freshness",
            )

        if most_recent.tzinfo is None:
            most_recent = most_recent.replace(tzinfo=UTC)
        now = datetime.now(UTC)
        staleness_minutes = (now - most_recent).total_seconds() / 60.0

        if staleness_minutes > max_staleness_minutes:
            status = CheckStatus.FAIL
            message = (
                f"'{column}' is {staleness_minutes:.1f} minutes stale "
                f"(most recent: {most_recent.isoformat()}), exceeding "
                f"{max_staleness_minutes} minute limit"
            )
        else:
            status = CheckStatus.PASS
            message = f"'{column}' is {staleness_minutes:.1f} minutes stale (within limit)"

        return CheckResult(
            check_name=self._name(),
            table=self.table,
            status=status,
            metric_value=round(staleness_minutes, 2),
            threshold=threshold_desc,
            message=message,
            details={"column": column, "most_recent": most_recent.isoformat()},
        )
