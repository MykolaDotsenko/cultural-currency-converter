"""Public holidays during a saved trip, worded once for every page that names them."""

from __future__ import annotations

from datetime import date, timedelta

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import in_place, of_place
from apps.common.data_text import local_text
from apps.common.date_text import date_range_text
from apps.countries.models import City, Country
from apps.countries.travel_notice import holidays_note
from apps.culture.calendar import PublicHolidayContextItem, build_calendar_context
from apps.culture.fact_list import fact_sources
from apps.culture.holiday_regions import CITY_HOLIDAY_REGIONS, holiday_region
from apps.culture.models import PublicHolidayObservation
from apps.travel.models import SavedScenario

_LONGEST_REVIEW = timedelta(days=89)


def has_holiday_list(country: Country, *, first: date, last: date) -> bool:
    """Whether every year of the stay has a published list, so that silence means no holiday."""

    years = set(range(first.year, last.year + 1))
    listed = PublicHolidayObservation.objects.filter(
        country=country, date__year__in=years, is_published=True
    )
    return years <= set(listed.order_by().values_list("date__year", flat=True).distinct())


def _nothing_found(country: Country, city: City | None, *, first: date, last: date) -> str:
    dates = _("on %(date_range_text)s") % {"date_range_text": date_range_text(first, month="M")}
    if first != last:
        dates = _("from %(date_range_text)s to %(date_range_text_2)s") % {
            "date_range_text": date_range_text(first, month="M"),
            "date_range_text_2": date_range_text(last, month="M"),
        }
    if not has_holiday_list(country, first=first, last=last):
        return _("We have no holiday list for %(there)s for these dates yet.") % {
            "there": of_place(country.name)
        }
    if city is not None:
        return _("No public holidays %(name)s %(dates)s.") % {
            "name": in_place(city.name),
            "dates": dates,
        }
    text = _("No national holidays %(there)s %(dates)s.") % {
        "there": in_place(country.name),
        "dates": dates,
    }
    if any(code == country.iso2 for code, _city in CITY_HOLIDAY_REGIONS):
        text += _(" Some regions have holidays of their own.")
    return text


def _share_of_stay(found: list[PublicHolidayContextItem], *, first: date, last: date) -> str:
    """Said only when holidays fill much of the stay, because then they shape the whole trip."""

    stay = (last - first).days + 1
    days = {
        item.date + timedelta(days=step)
        for item in found
        for step in range((item.last_day - item.date).days + 1)
        if item.date + timedelta(days=step) <= last
    }
    if len(days) < 3 or len(days) * 3 < stay:
        return ""
    if len(days) == stay:
        return _("All %(stay)s days fall on a holiday. ") % {"stay": stay}
    return _("%(len)s of the %(stay)s days fall on a holiday. ") % {"len": len(days), "stay": stay}


def build_trip_holidays(scenario: SavedScenario, *, as_of: date) -> dict[str, object] | None:
    """The days when places may be closed. ``None`` without dates or once the trip is over.

    It reads stored rows only and covers the first 90 days that are still ahead.
    """

    country, city = scenario.destination_country, scenario.destination_city
    if country is None or scenario.travel_start_date is None:
        return None
    first = max(as_of, scenario.travel_start_date)
    last = scenario.travel_end_date or scenario.travel_start_date
    if last < first:
        return None
    if note := holidays_note(country.iso2):
        return {"facts": None, "text": note, "truncated": ""}
    reviewed = min(last, first + _LONGEST_REVIEW)
    calendar = build_calendar_context(
        country=country,
        as_of=first,
        window_days=max(1, (reviewed - first).days),
        limit=6,
        region=holiday_region(country.iso2, city.slug) if city is not None else "",
    )
    found = [
        item
        for item in ((*calendar.today, *calendar.upcoming) if calendar is not None else ())
        # The calendar looks at least one day ahead, even for a trip of one day.
        if item.date <= reviewed
    ]
    rows = [
        {
            "label": local_text(item.name),
            "note": item.note,
            "value": date_range_text(item.date, item.end_date, month="M")
            if item.end_date
            else date_format(item.date, "l, j E Y"),
            "source_name": local_text(item.source_name),
            "source_url": item.source_url,
        }
        for item in found
    ]
    return {
        "facts": {"rows": rows, "sources": fact_sources(rows)} if rows else None,
        "text": _("%(share_of_stay)sShops, banks and offices may be closed or keep shorter hours.")
        % {"share_of_stay": _share_of_stay(found, first=first, last=last)}
        if rows
        else _nothing_found(country, city, first=first, last=reviewed),
        "truncated": _("We looked at the first 90 days, %(date_range_text)s.")
        % {"date_range_text": date_range_text(first, reviewed, month="M")}
        if last > reviewed
        else "",
    }
