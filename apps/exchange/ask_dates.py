"""The day or the month that a question about days off names: "is 6 January a holiday in Spain"."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

from apps.countries.models import Country
from apps.culture.calendar import PublicHolidayContextItem, build_calendar_context
from apps.culture.holiday_regions import holiday_region
from apps.culture.models import PublicHolidayObservation

SUNDAY = "sunday"
# Days that move from year to year are found by their name in the calendar.
FEASTS = {"good-friday": "Good Friday", "easter": "Easter", "thanksgiving": "Thanksgiving"}
_TOKEN_RE = re.compile(r"(\d\d)(?:-(\d\d))?")


@dataclass(frozen=True, slots=True)
class DaysOff:
    first: date
    whole_month: bool
    days: tuple[PublicHolidayContextItem, ...]


def known_date(token: str) -> str:
    """The token itself when it names a day or a month, otherwise an empty string."""

    if token == SUNDAY or token in FEASTS:
        return token
    match = _TOKEN_RE.fullmatch(token)
    if match is None or not 1 <= int(match[1]) <= 12:
        return ""
    # 2028 is a leap year, so the 29th of February is a day too.
    most = calendar.monthrange(2028, int(match[1]))[1]
    return token if match[2] is None or 1 <= int(match[2]) <= most else ""


def past_day(token: str, *, year: int, today: date) -> date | None:
    """The day a rate was asked for. Without a year it is the last time that day came round."""

    if token.startswith("-") and token[1:].isdecimal():
        return today - timedelta(days=int(token[1:]))
    match = _TOKEN_RE.fullmatch(known_date(token))
    if match is None or match[2] is None:
        return None
    month, day = int(match[1]), int(match[2])
    # Four years back always hold a 29th of February.
    for one in (year,) if year else range(today.year, today.year - 9, -1):
        if day <= calendar.monthrange(one, month)[1] and (found := date(one, month, day)) <= today:
            return found
    return None


def find_days_off(token: str, *, country_code: str, city_slug: str, today: date) -> DaysOff | None:
    """The next time this day or month comes round, if our calendar reaches that far."""

    if token in FEASTS:
        feast = (
            PublicHolidayObservation.objects.filter(
                country__iso2=country_code,
                is_published=True,
                national_holiday=True,
                name__startswith=FEASTS[token],
                date__gte=today,
            )
            .order_by("date")
            .first()
        )
        token = f"{feast.date:%m-%d}" if feast else ""
    match = _TOKEN_RE.fullmatch(known_date(token))
    if match is None:
        return None
    month, day = int(match[1]), int(match[2] or 0)
    for year in (today.year, today.year + 1):
        length = calendar.monthrange(year, month)[1]
        if day > length:
            continue
        first, last = date(year, month, day or 1), date(year, month, day or length)
        if last >= today:
            break
    else:
        return None
    country = Country.objects.filter(iso2=country_code).first()
    covered = PublicHolidayObservation.objects.filter(
        country=country, is_published=True, date__year=first.year
    ).exists()
    if country is None or not covered:
        return None
    found = build_calendar_context(
        country=country,
        as_of=first,
        window_days=max((last - first).days, 1),
        limit=6,
        region=holiday_region(country_code, city_slug) if city_slug else "",
    )
    days = (*found.today, *found.upcoming) if found else ()
    return DaysOff(first, not day, tuple(one for one in days if one.date <= last))
