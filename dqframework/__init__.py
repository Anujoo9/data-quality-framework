"""dqframework: a small, extensible, SQL-first data quality and observability framework.

The library runs config-driven checks (row counts, nulls, freshness, uniqueness,
accepted values, referential integrity) against any SQLAlchemy-supported
database and reports the results as a CLI table, a static HTML dashboard, or
a plain list of :class:`~dqframework.checks.base.CheckResult` objects for
programmatic use (e.g. inside an Airflow task or a dbt-adjacent quality gate).
"""

from dqframework.checks.base import Check, CheckResult, CheckStatus

__all__ = ["Check", "CheckResult", "CheckStatus"]
__version__ = "0.1.0"
