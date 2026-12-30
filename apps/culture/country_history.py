"""`/time-machine/JP/`: what a round sum was worth in one country, year by year, on one page.

The time machine answers for one year at a time and keeps the answer in a query, which no search
engine opens. This page has an address of its own and the same figures, from the same `build_trip`.
"""

from __future__ import annotations

from decimal import Decimal

from django.urls import reverse

from apps.common.country_text import local_name, local_order
from apps.common.data_text import local_text
from apps.common.number_text import shorten_rate
from apps.countries.theme_profiles import country_theme_key
from apps.culture.money_history import MONEY_COUNTRIES, MoneyCountry, load_money_history
from apps.culture.rate_history import rate_years, value_in_year, year_rate
from apps.culture.time_machine import (
    DIRECTION_THEN,
    build_trip,
    estimate_text,
    exact_text,
    sample_amount,
    year_change,
    year_range,
)
from apps.culture.time_machine_presentation import place_scene, trip_url

_EVERY = 5
# A year most readers can place, and one whose streets we have on file.
_LEAD_YEAR = 1970


def country_history_url(country_code: str) -> str:
    return reverse("country_history", kwargs={"country_code": country_code})


def history_links(*, without: str = "") -> list[dict[str, str]]:
    """Every country with a record, in the order of the page's language."""

    countries = sorted(MONEY_COUNTRIES.values(), key=lambda country: local_order(country.name))
    return [
        {"name": local_name(country.name), "url": country_history_url(country.iso2)}
        for country in countries
        if country.iso2 != without
    ]


def _years(country: MoneyCountry) -> list[int]:
    """Every fifth year, and the first and the last of each money, which people search for."""

    first, last = year_range(country.iso2)
    wanted = {first, last} | {year for year in range(first, last + 1) if year % _EVERY == 0}
    for era in country.eras[:-1]:
        if era.last_year is not None and first <= era.last_year <= last:
            wanted.add(era.last_year)
    return sorted(wanted)


def _row(country: MoneyCountry, year: int) -> dict[str, object]:
    amount = sample_amount(country, year)
    trip = build_trip(country, year=year, amount=amount, direction=DIRECTION_THEN)
    return {
        "year": year,
        "url": trip_url(country.iso2, year, amount),
        "then": exact_text(amount, trip.era),
        "today": estimate_text(trip.amount_now, country.current_era),
        # Four figures, because a yearly average carries no more meaning.
        "dollar": _dollar_text(country, year, trip.era.code.partition(" ")[0]),
    }


def _dollar_text(country: MoneyCountry, year: int, code: str) -> str:
    """One dollar in the money of that year, from the same records as "Rates through time"."""

    if country.iso2 == "US" or year not in rate_years("US", country.iso2):
        return ""
    rate = value_in_year(year_rate("US", country.iso2, year), country, year)
    return f"{shorten_rate(_four_figures(rate))} {code}"


def _four_figures(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1).scaleb(value.adjusted() - 3))


def _steepest_year(country: MoneyCountry) -> dict[str, object] | None:
    first, last = year_range(country.iso2)
    for year in range(first + 1, last + 1):
        change = year_change(country.iso2, year)
        if change is not None and change.steepest:
            return {"year": year, "percent": f"{change.percent:.0f}"}
    return None


def build_country_history(country: MoneyCountry) -> dict[str, object]:
    first, last = year_range(country.iso2)
    rows = [_row(country, year) for year in _years(country)]
    lead_year = min((int(row["year"]) for row in rows), key=lambda year: abs(year - _LEAD_YEAR))
    lead = next(row for row in rows if row["year"] == lead_year)
    return {
        "country_code": country.iso2,
        "country_name": country.name,
        "place": country.place,
        "theme": country_theme_key(country.iso2),
        **place_scene(country.iso2, lead_year),
        "currency_code": country.current_era.code,
        "today_year": load_money_history().years(country.iso2)[1],
        "first": first,
        "last": last,
        "lead": lead,
        "rows": rows,
        "has_dollar": any(row["dollar"] for row in rows),
        "steepest": _steepest_year(country),
        "caution": local_text(country.caution) if country.caution_before > first else "",
        "changes": [
            {
                "text": local_text(era.note),
                "source_label": era.source_label,
                "source_url": era.source_url,
            }
            for era in country.eras
            if era.note
        ],
        "guide_url": reverse("country_money_profile", args=[country.iso2]),
        "others": history_links(without=country.iso2),
    }
