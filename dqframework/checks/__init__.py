"""Concrete data quality check implementations.

Every check subclasses :class:`dqframework.checks.base.Check` and implements
:meth:`run`, which must issue a single, efficient aggregate SQL query via
SQLAlchemy Core and return a :class:`~dqframework.checks.base.CheckResult`.
"""

from dqframework.checks.accepted_values import AcceptedValues
from dqframework.checks.base import Check, CheckResult, CheckStatus
from dqframework.checks.freshness import Freshness
from dqframework.checks.null_percentage import NullPercentage
from dqframework.checks.referential_integrity import ReferentialIntegrity
from dqframework.checks.row_count_threshold import RowCountThreshold
from dqframework.checks.uniqueness import Uniqueness

#: Registry mapping the YAML config's ``type`` field to a check class.
#: Used by :mod:`dqframework.runner` to instantiate checks from config.
CHECK_REGISTRY: dict[str, type[Check]] = {
    "row_count_threshold": RowCountThreshold,
    "null_percentage": NullPercentage,
    "freshness": Freshness,
    "uniqueness": Uniqueness,
    "accepted_values": AcceptedValues,
    "referential_integrity": ReferentialIntegrity,
}

__all__ = [
    "Check",
    "CheckResult",
    "CheckStatus",
    "RowCountThreshold",
    "NullPercentage",
    "Freshness",
    "Uniqueness",
    "AcceptedValues",
    "ReferentialIntegrity",
    "CHECK_REGISTRY",
]
