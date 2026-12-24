from __future__ import annotations

from datetime import date

from django.utils.formats import date_format
from django.utils.translation import gettext_noop

from apps.common.language import page_language

# Django writes these with a capital letter, and Ukrainian does not inside a sentence. Being here,
# they get a translation of our own.
MONTHS = (
    gettext_noop("January"),
    gettext_noop("February"),
    gettext_noop("March"),
    gettext_noop("April"),
    gettext_noop("May"),
    gettext_noop("June"),
    gettext_noop("July"),
    gettext_noop("August"),
    gettext_noop("September"),
    gettext_noop("October"),
    gettext_noop("November"),
    gettext_noop("December"),
)


def date_range_text(start: date, end: date | None = None, *, month: str = "F") -> str:
    """Dates the way a person writes them: 12\u201318 March 2027.

    ``month`` is ``F`` for the full name and ``M`` for the short one. The full name takes the form
    that follows a day, which in Ukrainian differs from the name of the month alone.
    """

    if month == "F" or page_language() != "en":
        month = "E"
    if end is None or end == start:
        return date_format(start, f"j {month} Y")
    if (start.year, start.month) == (end.year, end.month):
        first = date_format(start, "j")
    else:
        first = date_format(start, f"j {month}" if start.year == end.year else f"j {month} Y")
    dash = "\u2013" if first.isdigit() else " \u2013 "
    return f"{first}{dash}{date_format(end, f'j {month} Y')}"
