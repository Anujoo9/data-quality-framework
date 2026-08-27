"""Uniqueness check.

Generated SQL (via SQLAlchemy Core, roughly, for columns=["id"])::

    SELECT id, count(*) AS occurrences
    FROM <table>
    GROUP BY id
    HAVING count(*) > 1

A single ``GROUP BY ... HAVING`` query does the duplicate detection
entirely server-side; only the (hopefully small) set of duplicate keys is
pulled back to Python, not the whole table. For a composite key,
``columns`` may list multiple column names and the ``GROUP BY`` covers all
of them.
"""

from __future__ import annotations

import logging

from sqlalchemy import MetaData, Table, func, select

from dqframework.checks.base import Check, CheckResult, CheckStatus

logger = logging.getLogger(__name__)

#: Cap on how many example duplicate keys to embed in the result/report.
_MAX_EXAMPLES = 10


class Uniqueness(Check):
    """Fails if any value (or combination of values) in ``columns`` repeats.

    Parameters
    ----------
    columns:
        A single column name (``str``) or a list of column names forming
        a composite key that must be unique together.

    Typical use: a primary/business key (customer id, order id, an
    (order_id, sku) line-item pair) that must never repeat, but where the
    database itself has no ``UNIQUE`` constraint enforcing it (common in
    warehouse tables loaded by an ELT tool).
    """

    check_type = "uniqueness"

    def run(self) -> CheckResult:
        raw_columns = self.params["columns"]
        columns: list[str] = [raw_columns] if isinstance(raw_columns, str) else list(raw_columns)
        threshold_desc = f"columns={columns}, allowed_duplicates=0"

        try:
            metadata = MetaData()
            table = Table(self.table, metadata, autoload_with=self.engine)
            cols = [table.c[c] for c in columns]
            query = (
                select(*cols, func.count().label("occurrences"))
                .select_from(table)
                .group_by(*cols)
                .having(func.count() > 1)
            )

            with self.engine.connect() as conn:
                duplicate_rows = conn.execute(query).all()
        except Exception as exc:  # noqa: BLE001
            logger.exception("uniqueness failed for %s%s", self.table, columns)
            return CheckResult(
                check_name=self._name(),
                table=self.table,
                status=CheckStatus.ERROR,
                metric_value=None,
                threshold=threshold_desc,
                message=f"Could not execute uniqueness check: {exc}",
            )

        duplicate_count = len(duplicate_rows)
        examples = [tuple(row[: len(columns)]) for row in duplicate_rows[:_MAX_EXAMPLES]]

        if duplicate_count:
            status = CheckStatus.FAIL
            message = (
                f"{duplicate_count} duplicate value(s) found for {columns} "
                f"(examples: {examples})"
            )
        else:
            status = CheckStatus.PASS
            message = f"No duplicate values found for {columns}"

        return CheckResult(
            check_name=self._name(),
            table=self.table,
            status=status,
            metric_value=duplicate_count,
            threshold=threshold_desc,
            message=message,
            details={"columns": columns, "examples": [str(e) for e in examples]},
        )
