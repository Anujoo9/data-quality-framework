"""Config-driven execution of data quality checks.

A YAML config lists tables and, for each table, the checks to run against
it along with their parameters. :func:`load_config` parses and validates
the shape of that file; :class:`Runner` instantiates the corresponding
:class:`~dqframework.checks.base.Check` subclasses (via
:data:`dqframework.checks.CHECK_REGISTRY`) and executes them against a
caller-supplied SQLAlchemy engine.

Example config::

    tables:
      - name: customers
        checks:
          - type: null_percentage
            params: {column: email, max_percent: 5}
          - type: uniqueness
            params: {columns: customer_id}
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.engine import Engine

from dqframework.checks import CHECK_REGISTRY
from dqframework.checks.base import CheckResult, CheckStatus

logger = logging.getLogger(__name__)


class ConfigError(ValueError):
    """Raised when a checks config file is malformed."""


@dataclass(frozen=True, slots=True)
class RunSummary:
    """Aggregate outcome of a full run, for a quick pass/fail decision."""

    results: list[CheckResult]

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.status is CheckStatus.PASS)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status is CheckStatus.FAIL)

    @property
    def errored(self) -> int:
        return sum(1 for r in self.results if r.status is CheckStatus.ERROR)

    @property
    def ok(self) -> bool:
        """True only if every check PASSed (no FAILs, no ERRORs)."""
        return self.failed == 0 and self.errored == 0


def load_config(path: str | Path) -> list[dict[str, Any]]:
    """Load and shallow-validate a checks YAML config.

    Returns the list of table entries, each shaped like::

        {"name": "customers", "checks": [{"type": "...", "params": {...}}, ...]}

    Raises
    ------
    ConfigError
        If the file is missing the top-level ``tables`` key, or a table/
        check entry is malformed.
    """
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text())
    except OSError as exc:
        raise ConfigError(f"Could not read config file {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc

    if not isinstance(raw, dict) or "tables" not in raw:
        raise ConfigError(f"Config {path} must have a top-level 'tables' key")

    tables = raw["tables"]
    if not isinstance(tables, list) or not tables:
        raise ConfigError(f"Config {path}: 'tables' must be a non-empty list")

    for entry in tables:
        if "name" not in entry:
            raise ConfigError(f"Config {path}: table entry missing 'name': {entry}")
        for check in entry.get("checks", []):
            if "type" not in check:
                raise ConfigError(
                    f"Config {path}: check for table '{entry['name']}' missing 'type': {check}"
                )
            if check["type"] not in CHECK_REGISTRY:
                raise ConfigError(
                    f"Config {path}: unknown check type '{check['type']}' for table "
                    f"'{entry['name']}'. Known types: {sorted(CHECK_REGISTRY)}"
                )

    return tables


class Runner:
    """Executes the checks described by a config against a SQLAlchemy engine."""

    def __init__(self, engine: Engine, tables_config: list[dict[str, Any]]) -> None:
        self.engine = engine
        self.tables_config = tables_config

    @classmethod
    def from_config_file(cls, engine: Engine, config_path: str | Path) -> Runner:
        """Convenience constructor: load YAML config, then build a Runner."""
        return cls(engine, load_config(config_path))

    def run(self) -> RunSummary:
        """Run every configured check and return the aggregate summary.

        A single check raising an unexpected exception (a bug, not a data
        problem) is caught and converted to an ERROR result so that one
        broken check does not abort the rest of the suite -- important
        when this runs unattended as a scheduled quality gate.
        """
        results: list[CheckResult] = []

        for table_entry in self.tables_config:
            table_name: str = table_entry["name"]
            for check_entry in table_entry.get("checks", []):
                check_type: str = check_entry["type"]
                params: dict[str, Any] = check_entry.get("params", {}) or {}
                check_cls = CHECK_REGISTRY[check_type]
                check = check_cls(self.engine, table_name, **params)

                logger.info("Running %s on %s", check_type, table_name)
                try:
                    result = check.run()
                except Exception as exc:  # noqa: BLE001 - isolate one bad check from the rest
                    logger.exception("Unhandled error running %s on %s", check_type, table_name)
                    result = CheckResult(
                        check_name=f"{check_type}:{table_name}",
                        table=table_name,
                        status=CheckStatus.ERROR,
                        metric_value=None,
                        threshold=None,
                        message=f"Unhandled exception: {exc}",
                    )
                results.append(result)

        return RunSummary(results=results)
