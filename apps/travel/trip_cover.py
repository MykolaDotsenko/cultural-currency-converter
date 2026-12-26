"""A saved trip as a poster: what it says, never what the trip should cost."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.common.counts import days_text
from apps.common.data_text import local_text
from apps.common.date_text import date_range_text
from apps.common.number_text import group_thousands
from apps.countries.place_photos import PlacePhoto
from apps.countries.share_picture import DEFAULT_INK, CoverPoster, can_draw
from apps.countries.theme_profiles import country_theme_profile
from apps.travel.models import SavedScenario, SavedScenarioObservationKind


def travel_dates_text(start: date | None, end: date | None) -> str:
    return "" if start is None else date_range_text(start, end)


def _amount_text(amount: Decimal, code: str, minor_units: int) -> str:
    text = f"{amount.quantize(Decimal(1).scaleb(-minor_units), rounding=ROUND_HALF_UP):f}"
    if "." in text:
        whole, _dot, fraction = text.partition(".")
        text = whole if not fraction.strip("0") else text
    return f"{group_thousands(text)} {code}"


def cover_place(scenario: SavedScenario) -> str:
    assert scenario.destination_country is not None
    country = local_name(scenario.destination_country.name)
    city = (
        local_name(scenario.destination_city.name) if scenario.destination_city is not None else ""
    )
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
        lines = [days_text(days)]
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
            day = date_format(first.effective_date, "j E Y")
            note = _("%(local)s at the rate of %(day)s") % {"local": local, "day": day}
    profile = country_theme_profile(scenario.destination_country.iso2)
    return CoverPoster(
        kicker=place if title != place else local_name(scenario.destination_country.name),
        title=title,
        lines=tuple(line for line in lines if line),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=scenario.destination_currency.code,
        photo=photo.file,
        photo_caption=f"{local_text(photo.title)}. "
        + _("Photo: %(author)s") % {"author": photo.author_line},
        figure=figure,
        figure_note=note,
    )
