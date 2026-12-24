from __future__ import annotations

from datetime import date

from django.utils.formats import date_format


def date_range_text(start: date, end: date | None = None, *, month: str = "F") -> str:
    """Dates the way a person writes them: 12\u201318 March 2027.

    ``month`` is ``F`` for the full name and ``M`` for the short one. The full name takes the form
    that follows a day, which in Ukrainian differs from the name of the month alone.
    """

    month = "E" if month == "F" else month
    if end is None or end == start:
        return date_format(start, f"j {month} Y")
    if (start.year, start.month) == (end.year, end.month):
        first = date_format(start, "j")
    else:
        first = date_format(start, f"j {month}" if start.year == end.year else f"j {month} Y")
    dash = "\u2013" if first.isdigit() else " \u2013 "
    return f"{first}{dash}{date_format(end, f'j {month} Y')}"
