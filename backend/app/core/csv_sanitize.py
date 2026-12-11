"""Spreadsheet formula-injection neutralization for CSV exports (issue #84).

Spreadsheet applications — Excel, LibreOffice Calc, Google Sheets —
evaluate CSV cells that begin with ``=``, ``+``, ``-``, ``@``, TAB or CR as
formulas or DDE commands when a user opens an exported file. PulseGrid's
CSV exports embed user-controlled strings (monitor, group, organization
and user names, webhook labels, delivery error messages), so a WriterRole
member could otherwise plant a payload such as ``+2+2+cmd|'/C calc'!A0``
that executes for every member who downloads and opens the report.
``csv.writer`` does not help here: it only quotes fields containing
delimiters, quotes or newlines, so a comma-free payload is emitted bare.

Per OWASP's CSV-injection guidance, :func:`neutralize_csv_cell` prefixes
formula-leading *string* cells with a single quote, which forces every
mainstream spreadsheet application to treat the cell as literal text.
Non-string cells pass through untouched so numeric columns keep their
numeric typing — a numeric ``-5.3`` is parsed as a number, never as a
formula.

:func:`neutralize_csv_row` maps a whole row, and :class:`SanitizingCsvWriter`
wraps ``csv.writer`` so the export endpoints get the defense by construction:
every cell of every row is sanitized at write time rather than at each call
site.
"""

import csv
from collections.abc import Iterable
from typing import Any

# Leading characters spreadsheet applications treat as formula/DDE starters
# (OWASP CSV-injection guidance: ``=``, ``+``, ``-``, ``@``, TAB and CR).
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

# Prefix that forces spreadsheet applications to render the cell as text.
NEUTRALIZER_PREFIX = "'"


def neutralize_csv_cell(value: Any) -> Any:
    """Return *value* with a formula-leading string cell neutralized.

    Strings beginning with ``=``, ``+``, ``-``, ``@``, TAB or CR get a
    single-quote prefix; every other value (including numbers and None)
    is returned unchanged.
    """
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return NEUTRALIZER_PREFIX + value
    return value


def neutralize_csv_row(row: Iterable[Any]) -> list[Any]:
    """Neutralize every cell of one CSV row."""
    return [neutralize_csv_cell(cell) for cell in row]


class SanitizingCsvWriter:
    """``csv.writer`` wrapper that neutralizes formula-leading string cells.

    Only cell *values* are touched; CSV formatting (delimiter, quoting,
    line terminator) belongs to the underlying writer and is untouched.
    Exposes the ``writerow``/``writerows`` surface the export endpoints
    use; anything else is not part of this wrapper's contract.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._writer = csv.writer(*args, **kwargs)

    def writerow(self, row: Iterable[Any]) -> Any:
        return self._writer.writerow(neutralize_csv_row(row))

    def writerows(self, rows: Iterable[Iterable[Any]]) -> Any:
        return self._writer.writerows(neutralize_csv_row(row) for row in rows)
