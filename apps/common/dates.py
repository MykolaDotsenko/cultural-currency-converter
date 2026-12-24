"""Dates in the words of the page's language."""

from datetime import UTC, datetime

from django.utils.formats import date_format


def moment_text(value: datetime) -> str:
    """When a rate was read, in the one clock that every reader can compare with."""

    return date_format(value.astimezone(UTC), "SHORT_DATETIME_FORMAT") + " UTC"
