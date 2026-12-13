"""Portable SQL time-delta expressions for aggregate queries.

The dashboard-stats and incident-metrics aggregates (issue #195) compute
``(ended - started)`` inside ``AVG`` / ``CASE`` expressions, but the two
supported dialects spell that differently:

- SQLite has no interval type, and ``strftime('%s', ...)`` truncates to
  whole seconds — a ``julianday`` difference keeps the sub-second
  precision the pre-fix Python (``timedelta.total_seconds()``) had, so
  the rounded MTTA/MTTR values do not shift.
- Postgres (and any dialect with ``EXTRACT``) subtracts
  ``timestamp`` values natively via ``EXTRACT(EPOCH FROM ...)``.

A NULL operand yields NULL, so ``AVG`` skips rows missing either
timestamp — matching the ``if acknowledged is not None`` guards the
pre-fix Python used — and a comparison against NULL is never true, so
``CASE`` predicates skip those rows too.
"""

from sqlalchemy import ColumnElement, extract
from sqlalchemy.sql import func


def delta_seconds(started: ColumnElement, ended: ColumnElement, dialect_name: str) -> ColumnElement:
    """SQL expression for ``(ended - started)`` in seconds.

    ``dialect_name`` is the active bind's ``dialect.name`` (``"sqlite"``
    in tests, ``"postgresql"`` in production). Returns a float/numeric
    expression; NULL when either operand is NULL.
    """
    if dialect_name == "sqlite":
        return (func.julianday(ended) - func.julianday(started)) * 86400.0
    return extract("epoch", ended) - extract("epoch", started)
