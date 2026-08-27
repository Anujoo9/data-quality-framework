"""Referential integrity ("foreign key") check.

Generated SQL (via SQLAlchemy Core, roughly, for column="customer_id",
ref_table="customers", ref_column="customer_id")::

    SELECT o.customer_id, count(*) AS occurrences
    FROM orders AS o
    LEFT JOIN customers AS r ON o.customer_id = r.customer_id
    WHERE o.customer_id IS NOT NULL AND r.customer_id IS NULL
    GROUP BY o.customer_id

A single LEFT JOIN anti-join query, computed entirely server-side, finds
every value on the "many" side that has no matching row on the referenced
table -- the same technique the database itself would use to validate a
``FOREIGN KEY`` constraint, applied here across warehouse tables that
usually don't (and often can't, for load-performance reasons) have real
FK constraints defined.
"""

from __future__ import annotations

import logging

from sqlalchemy import MetaData, Table, func, select

from dqframework.checks.base import Check, CheckResult, CheckStatus

logger = logging.getLogger(__name__)


class ReferentialIntegrity(Check):
    """Fails if any value in ``column`` has no match in a referenced table/column.

    Parameters
    ----------
    column:
        The "foreign key" column on this check's table.
    ref_table:
        The referenced table name.
    ref_column:
        The referenced column name (typically the referenced table's
        primary key).

    Typical use: ``orders.customer_id`` must reference a real
    ``customers.customer_id`` -- catches late-arriving or dropped
    dimension rows, a common source of broken joins in downstream
    reporting.
    """

    check_type = "referential_integrity"

    def run(self) -> CheckResult:
        column: str = self.params["column"]
        ref_table_name: str = self.params["ref_table"]
        ref_column: str = self.params["ref_column"]
        threshold_desc = f"references={ref_table_name}.{ref_column}"

        try:
            metadata = MetaData()
            table = Table(self.table, metadata, autoload_with=self.engine)
            ref_table = Table(ref_table_name, metadata, autoload_with=self.engine)

            fk_col = table.c[column]
            pk_col = ref_table.c[ref_column]

            query = (
                select(fk_col, func.count().label("occurrences"))
                .select_from(table.outerjoin(ref_table, fk_col == pk_col))
                .where(fk_col.is_not(None), pk_col.is_(None))
                .group_by(fk_col)
            )

            with self.engine.connect() as conn:
                orphan_rows = conn.execute(query).all()
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "referential_integrity failed for %s.%s -> %s.%s",
                self.table,
                column,
                ref_table_name,
                ref_column,
            )
            return CheckResult(
                check_name=self._name(),
                table=self.table,
                status=CheckStatus.ERROR,
                metric_value=None,
                threshold=threshold_desc,
                message=f"Could not execute referential integrity check: {exc}",
            )

        orphan_count = sum(row.occurrences for row in orphan_rows)
        orphan_values = [row[0] for row in orphan_rows]

        if orphan_count:
            status = CheckStatus.FAIL
            message = (
                f"{orphan_count} row(s) in '{self.table}.{column}' reference "
                f"missing '{ref_table_name}.{ref_column}' values: {orphan_values}"
            )
        else:
            status = CheckStatus.PASS
            message = (
                f"All non-null '{column}' values have a matching "
                f"'{ref_table_name}.{ref_column}'"
            )

        return CheckResult(
            check_name=self._name(),
            table=self.table,
            status=status,
            metric_value=orphan_count,
            threshold=threshold_desc,
            message=message,
            details={
                "column": column,
                "ref_table": ref_table_name,
                "ref_column": ref_column,
                "orphan_values": [str(v) for v in orphan_values],
            },
        )
