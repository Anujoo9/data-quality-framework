"""Abstract base class and result type shared by every check.

Design notes
------------
Each concrete :class:`Check` is a small, self-contained unit that:

1. Is constructed with a SQLAlchemy :class:`~sqlalchemy.engine.Engine`, a
   table name, and check-specific parameters (a threshold, a column name,
   an allowed set of values, ...).
2. Implements :meth:`Check.run`, which builds *one* SQLAlchemy Core query
   (an aggregate: ``COUNT``, ``SUM(CASE WHEN ...)``, ``MAX(...)``, an
   anti-join, etc.) and executes it. No check ever pulls a full table into
   Python memory -- see the "Design Notes" section of the README for why
   that matters at production table sizes.
3. Returns a :class:`CheckResult`, a small structured, serializable record
   that the runner, CLI, and HTML report all consume uniformly.

Using SQLAlchemy Core (rather than the ORM, and rather than hand-written
dialect-specific SQL strings) means the exact same Python check classes can
run against Postgres, Snowflake, MySQL, SQLite, etc. -- only the connection
string / engine changes. See each check module's docstring for the actual
SQL it generates.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


class CheckStatus(str, Enum):
    """Outcome of a single check run.

    ``ERROR`` is distinct from ``FAIL``: a ``FAIL`` means the check ran
    successfully and the data violated the rule (e.g. 12% nulls against a
    5% threshold). An ``ERROR`` means the check itself could not complete
    (e.g. the table or column does not exist, the connection dropped). This
    distinction matters operationally -- a wave of ``ERROR``s usually means
    a schema change or an outage, not a data quality regression, and should
    probably page someone differently than a ``FAIL``.
    """

    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """The structured outcome of one check execution.

    Every check, regardless of type, produces exactly one of these. This
    uniform shape is what lets the CLI table, the HTML report, and any
    downstream consumer (e.g. writing results to a metadata table for
    trend analysis) all work off a single list of results.
    """

    check_name: str
    table: str
    status: CheckStatus
    metric_value: float | int | str | None
    threshold: str | None
    message: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        """True only for a clean PASS. FAIL and ERROR both count as not-passed."""
        return self.status is CheckStatus.PASS

    def to_dict(self) -> dict[str, Any]:
        """JSON/YAML-friendly representation, e.g. for logging or a metadata sink."""
        return {
            "check_name": self.check_name,
            "table": self.table,
            "status": self.status.value,
            "metric_value": self.metric_value,
            "threshold": self.threshold,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "details": self.details,
        }


class Check(ABC):
    """Base class for all data quality checks.

    Subclasses implement :meth:`run` and should keep it to a single query
    against ``self.engine`` wherever possible. The constructor deliberately
    takes only primitives (table/column names, thresholds) so that checks
    are trivially constructible both from Python code and from a YAML
    config (see :mod:`dqframework.runner`).
    """

    #: Short, stable identifier used in config files and reports.
    #: Subclasses must override this.
    check_type: str = "base"

    def __init__(self, engine: Engine, table: str, **params: Any) -> None:
        self.engine = engine
        self.table = table
        self.params = params

    @abstractmethod
    def run(self) -> CheckResult:
        """Execute the check and return a :class:`CheckResult`.

        Implementations should catch only the specific, expected failure
        modes of their own query (e.g. a missing column) and translate them
        into a ``CheckStatus.ERROR`` result rather than letting the runner
        crash -- one bad table should not stop the rest of the suite from
        running. Truly unexpected exceptions should still propagate.
        """
        raise NotImplementedError

    def _name(self) -> str:
        """Human-readable identifier for this check instance, used in reports."""
        return f"{self.check_type}:{self.table}"

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"<{self.__class__.__name__} table={self.table!r} params={self.params!r}>"
