"""Null percentage check.

Generated SQL (via SQLAlchemy Core, roughly)::

    SELECT
        count(*) AS total,
        sum(CASE WHEN <column> IS NULL THEN 1 ELSE 0 END) AS null_count
    FROM <table>

One aggregate query computes both the total row count and the null count
in the same pass over the table; the percentage is derived in Python from
the two scalars.
"""

from __future__ import annotations

import logging

from sqlalchemy import MetaData, Table, case, func, select

from dqframework.checks.base import Check, CheckResult, CheckStatus

logger = logging.getLogger(__name__)


class NullPercentage(Check):
    """Fails if more than ``max_percent`` of a column's values are ``NULL``.

    Parameters
    ----------
    column:
        Column to inspect.
    max_percent:
        Maximum allowed percentage of NULLs, 0-100 (e.g. ``5.0`` allows up
        to 5% nulls).

    An empty table (zero rows) is treated as a PASS with 0% nulls -- there
    is nothing to violate the threshold.
    """

    check_type = "null_percentage"

    def run(self) -> CheckResult:
        column: str = self.params["column"]
        max_percent: float = float(self.params["max_percent"])
        threshold_desc = f"max_percent={max_percent}"

        try:
            metadata = MetaData()
            table = Table(self.table, metadata, autoload_with=self.engine)
            col = table.c[column]
            null_count_expr = func.sum(case((col.is_(None), 1), else_=0))
            query = select(
                func.count().label("total"),
                null_count_expr.label("null_count"),
            ).select_from(table)

            with self.engine.connect() as conn:
                total, null_count = conn.execute(query).one()
        except Exception as exc:  # noqa: BLE001
            logger.exception("null_percentage failed for %s.%s", self.table, column)
            return CheckResult(
                check_name=self._name(),
                table=self.table,
                status=CheckStatus.ERROR,
                metric_value=None,
                threshold=threshold_desc,
                message=f"Could not execute null percentage check: {exc}",
            )

        null_count = null_count or 0
        pct = (null_count / total * 100.0) if total else 0.0

        if pct > max_percent:
            status = CheckStatus.FAIL
            message = (
                f"{null_count}/{total} rows ({pct:.2f}%) have NULL '{column}', "
                f"exceeding {max_percent}%"
            )
        else:
            status = CheckStatus.PASS
            message = f"{null_count}/{total} rows ({pct:.2f}%) have NULL '{column}'"

        return CheckResult(
            check_name=self._name(),
            table=self.table,
            status=status,
            metric_value=round(pct, 4),
            threshold=threshold_desc,
            message=message,
            details={"column": column, "null_count": int(null_count), "total": int(total)},
        )
