"""Row count threshold check.

Generated SQL (via SQLAlchemy Core, roughly)::

    SELECT count(*) AS row_count
    FROM <table>

A single scalar aggregate query -- the count is computed server-side, no
rows are transferred to Python.
"""

from __future__ import annotations

import logging

from sqlalchemy import MetaData, Table, func, select

from dqframework.checks.base import Check, CheckResult, CheckStatus

logger = logging.getLogger(__name__)


class RowCountThreshold(Check):
    """Fails if a table's row count falls outside ``[min_rows, max_rows]``.

    Parameters
    ----------
    min_rows:
        Minimum acceptable row count (inclusive). ``None`` disables the
        lower bound.
    max_rows:
        Maximum acceptable row count (inclusive). ``None`` disables the
        upper bound.

    Typical use: catch a load job that silently produced zero (or far
    fewer than expected) rows, or a runaway job that duplicated a source
    table.
    """

    check_type = "row_count_threshold"

    def run(self) -> CheckResult:
        min_rows: int | None = self.params.get("min_rows")
        max_rows: int | None = self.params.get("max_rows")
        threshold_desc = f"min={min_rows}, max={max_rows}"

        try:
            metadata = MetaData()
            table = Table(self.table, metadata, autoload_with=self.engine)
            query = select(func.count().label("row_count")).select_from(table)

            with self.engine.connect() as conn:
                row_count = conn.execute(query).scalar_one()
        except Exception as exc:  # noqa: BLE001 - reflection/connectivity errors -> ERROR result
            logger.exception("row_count_threshold failed for table %s", self.table)
            return CheckResult(
                check_name=self._name(),
                table=self.table,
                status=CheckStatus.ERROR,
                metric_value=None,
                threshold=threshold_desc,
                message=f"Could not execute row count check: {exc}",
            )

        violations = []
        if min_rows is not None and row_count < min_rows:
            violations.append(f"{row_count} < min {min_rows}")
        if max_rows is not None and row_count > max_rows:
            violations.append(f"{row_count} > max {max_rows}")

        if violations:
            status = CheckStatus.FAIL
            message = f"Row count {row_count} out of bounds: {'; '.join(violations)}"
        else:
            status = CheckStatus.PASS
            message = f"Row count {row_count} within [{min_rows}, {max_rows}]"

        return CheckResult(
            check_name=self._name(),
            table=self.table,
            status=status,
            metric_value=row_count,
            threshold=threshold_desc,
            message=message,
        )
