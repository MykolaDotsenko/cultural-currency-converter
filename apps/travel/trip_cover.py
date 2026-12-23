"""A saved trip as a poster: what it says, never what the trip should cost."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.utils.formats import date_format

from apps.common.number_text import group_thousands
from apps.countries.place_photos import PlacePhoto
from apps.countries.share_picture import DEFAULT_INK, CoverPoster, can_draw
from apps.countries.theme_profiles import country_theme_profile
from apps.travel.models import SavedScenario, SavedScenarioObservationKind


def travel_dates_text(start: date | None, end: date | None) -> str:
    """Dates the way a person writes them: 12–18 March 2027."""

    if start is None:
        return ""
    if end is None or end == start:
        return date_format(start, "j F Y")
    if (start.year, start.month) == (end.year, end.month):
        first = date_format(start, "j")
    else:
        first = date_format(start, "j F" if start.year == end.year else "j F Y")
    dash = "\u2013" if first.isdigit() else " \u2013 "
    return f"{first}{dash}{date_format(end, 'j F Y')}"


def _amount_text(amount: Decimal, code: str, minor_units: int) -> str:
    text = f"{round(amount, minor_units):f}"
    if "." in text:
        whole, _dot, fraction = text.partition(".")
        text = whole if not fraction.strip("0") else text
    return f"{group_thousands(text)} {code}"


def cover_place(scenario: SavedScenario) -> str:
    assert scenario.destination_country is not None
    country = scenario.destination_country.name
    city = scenario.destination_city.name if scenario.destination_city is not None else ""
    # Singapore, Singapore says it twice.
    return f"{city}, {country}" if city and city != country else country


def cover_title(scenario: SavedScenario) -> tuple[str, bool]:
    """The trip's own name, or its place when it has none or its letters cannot be drawn."""

    title = " ".join(scenario.title.split())
    if title and can_draw(title):
        return title, True
    place = scenario.destination_city or scenario.destination_country
    assert place is not None
    return place.name, not title


def build_trip_cover(scenario: SavedScenario, photo: PlacePhoto) -> CoverPoster:
    assert scenario.destination_country is not None
    title, _whole = cover_title(scenario)
    place = cover_place(scenario)
    lines = [travel_dates_text(scenario.travel_start_date, scenario.travel_end_date)]
    if not lines[0] and scenario.duration_days:
        days = scenario.duration_days
        lines = [f"{days} day{'s' if days != 1 else ''}"]
    figure = note = ""
    if scenario.cover_shows_amount:
        home = scenario.source_currency
        figure = _amount_text(scenario.source_amount, home.code, home.minor_units)
        first = next(
            (
                item
                for item in scenario.observations.all()
                if item.kind == SavedScenarioObservationKind.INITIAL
            ),
            None,
        )
        there = scenario.destination_currency
        if first is not None and there.code != home.code:
            local = _amount_text(first.output_amount, there.code, there.minor_units)
            day = date_format(first.effective_date, "j F Y")
            note = f"{local} at the rate of {day}"
    profile = country_theme_profile(scenario.destination_country.iso2)
    return CoverPoster(
        kicker=place if title != place else scenario.destination_country.name,
        title=title,
        lines=tuple(line for line in lines if line),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=scenario.destination_currency.code,
        photo=photo.file,
        photo_caption=f"{photo.title}. Photo: {photo.author_line}",
        figure=figure,
        figure_note=note,
    )
