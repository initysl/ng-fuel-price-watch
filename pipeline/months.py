"""Month arithmetic on first-of-month dates.

extract/excel.py has a private copy of add_months. Leave it alone for now; it can import
this one later.
"""

import calendar
import datetime as dt


def add_months(month: dt.date, n: int) -> dt.date:
    """First day of the month ``n`` months after ``month`` (``n`` may be negative)."""
    year, m0 = divmod(month.year * 12 + month.month - 1 + n, 12)
    return dt.date(year, m0 + 1, 1)


def month_end(month: dt.date) -> dt.date:
    """Last day of the month that ``month`` falls in."""
    return dt.date(month.year, month.month, calendar.monthrange(month.year, month.month)[1])
