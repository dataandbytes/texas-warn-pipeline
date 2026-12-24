"""Small invented workbooks, so each rule is tested on its own."""
import io
from datetime import datetime

import openpyxl

from texas_warn.source import COLUMNS


def row(notice="2023-05-01", site="Acme", jobs=100, layoff="2023-06-30", city="Austin", county="Travis", wda="Capital Area WDA", received=None):
    d = lambda s: datetime.fromisoformat(s) if s else None
    return (d(notice), site, county, wda, jobs, d(layoff), d(received or notice), city)


def raw(*rows):
    return [{"source_row": i, **dict(zip(COLUMNS, r))} for i, r in enumerate(rows, 2)]


def workbook(*rows, header=COLUMNS) -> bytes:
    book = openpyxl.Workbook()
    book.active.append(header)
    for r in rows:
        book.active.append(r)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
