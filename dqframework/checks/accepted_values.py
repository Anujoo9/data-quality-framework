"""Accepted values (enum membership) check.

Generated SQL (via SQLAlchemy Core, roughly, for column="status",
values=["pending", "shipped"])::

    SELECT status, count(*) AS occurrences
    FROM <table>
    WHERE status NOT IN ('pending', 'shipped')
    GROUP BY status

A single ``WHERE ... NOT IN (...) GROUP BY`` query returns only the
distinct *offending* values and their counts -- never the full table.
"""

from __future__ import annotations

import logging

from sqlalchemy import MetaData, Table, func, select

from dqframework.checks.base import Check, CheckResult, CheckStatus

logger = logging.getLogger(__name__)


class AcceptedValues(Check):
    """Fails if a column contains any value outside an allowed set.

    Parameters
    ----------
    column:
        Column to inspect.
    allowed_values:
        Iterable of allowed values (e.g. an enum's members).
    allow_null:
        If ``True`` (default), ``NULL`` values are not treated as
        violations (pair with a :class:`~dqframework.checks.null_percentage.NullPercentage`
        check if nulls need their own bound). If ``False``, ``NULL`` is
        also treated as an offending value.

    Typical use: a ``status`` or ``type`` column that should only ever
    hold values from a known, small enum -- catches upstream schema drift
    or a new unmapped value slipping through a transform.
    """

    check_type = "accepted_values"

    def run(self) -> CheckResult:
        column: str = self.params["column"]
        allowed_values: list = list(self.params["allowed_values"])
        allow_null: bool = self.params.get("allow_null", True)
        threshold_desc = f"allowed_values={allowed_values}"

        try:
            metadata = MetaData()
            table = Table(self.table, metadata, autoload_with=self.engine)
            col = table.c[column]

            condition = col.notin_(allowed_values)
            # if/else (not a ternary) reads more clearly here: two structurally
            # different SQL predicates, not a single value picked between two options.
            if allow_null:  # noqa: SIM108
                condition = condition & col.is_not(None)
            else:
                condition = condition | col.is_(None)

            query = (
                select(col, func.count().label("occurrences"))
                .select_from(table)
                .where(condition)
                .group_by(col)
            )

            with self.engine.connect() as conn:
                offending_rows = conn.execute(query).all()
        except Exception as exc:  # noqa: BLE001
            logger.exception("accepted_values failed for %s.%s", self.table, column)
            return CheckResult(
                check_name=self._name(),
                table=self.table,
                status=CheckStatus.ERROR,
                metric_value=None,
                threshold=threshold_desc,
                message=f"Could not execute accepted values check: {exc}",
            )

        total_offending = sum(row.occurrences for row in offending_rows)
        offending_values = [row[0] for row in offending_rows]

        if total_offending:
            status = CheckStatus.FAIL
            message = (
                f"{total_offending} row(s) in '{column}' have values outside "
                f"{allowed_values}: found {offending_values}"
            )
        else:
            status = CheckStatus.PASS
            message = f"All values in '{column}' are within {allowed_values}"

        return CheckResult(
            check_name=self._name(),
            table=self.table,
            status=status,
            metric_value=total_offending,
            threshold=threshold_desc,
            message=message,
            details={"column": column, "offending_values": [str(v) for v in offending_values]},
        )
