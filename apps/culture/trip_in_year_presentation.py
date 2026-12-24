from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.common.data_text import local_text
from apps.countries.scene_presentation import country_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.period_photos import (
    PERIOD_PHOTO_WIDTHS,
    PeriodPhoto,
    period_photo,
    period_photo_component,
)
from apps.culture.time_machine import DIRECTION_NOW, estimate_text, exact_text
from apps.culture.time_machine_presentation import reach_text, trip_url
from apps.culture.trip_in_year import TripInYear, suggested_year

_STOP_YEARS = (1965, 1975, 1985, 1995, 2005, 2015)


def trip_in_year_url(
    home: str, there: str, amount: Decimal, *, year: int | None = None, name: str = "trip_in_year"
) -> str:
    query: dict[str, object] = {"to": there, "amount": f"{amount.normalize():f}"}
    if home:
        query = {"from": home, **query}
    if year is not None:
        query["year"] = year
    return f"{reverse(name)}?{urlencode(query)}"


def photo_file(photo: PeriodPhoto) -> Path:
    return Path(settings.BASE_DIR) / "static" / photo.static_path(PERIOD_PHOTO_WIDTHS[-1])


def trip_in_year_link(
    *, home: str, there: str, currency_code: str, amount: Decimal
) -> dict[str, str | int] | None:
    """An entry for a finished conversion or a saved trip, or None when the pair has no answer.

    When only the money is known, the one country that uses it is taken; several countries share
    the euro, so there the page asks.
    """

    destination = MONEY_COUNTRIES.get(there)
    if destination is None or amount <= 0 or home == there:
        return None
    users = [
        code
        for code, country in MONEY_COUNTRIES.items()
        if country.current_era.code == currency_code and code != there
    ]
    if (home and home not in users) or not users:
        return None
    if not home and len(users) == 1:
        home = users[0]
    known = home or users[0]
    minor_units = MONEY_COUNTRIES[known].current_era.minor_units
    if amount != amount.quantize(Decimal(1).scaleb(-minor_units)):
        return None
    year = suggested_year(known, there)
    if year is None:
        return None
    return {
        "year": year,
        "place": destination.place,
        "href": trip_in_year_url(home, there, amount, year=year),
    }


def country_using(currency_code: str) -> str:
    """The one country of the time machine that uses this money today, or nothing when shared."""

    users = [
        code
        for code, country in MONEY_COUNTRIES.items()
        if country.current_era.code == currency_code
    ]
    return users[0] if len(users) == 1 else ""


def build_trip_in_year_component(view: TripInYear) -> dict[str, object]:
    trip, journey = view.trip, view.journey
    home, there, year = trip.country, journey.country, trip.year
    amount = trip.amount_now

    def step(target: int) -> dict[str, object] | None:
        if not view.first_year <= target <= view.last_year:
            return None
        return {
            "year": target,
            "url": trip_in_year_url(home.iso2, there.iso2, amount, year=target),
            "current": target == year,
        }

    photo = period_photo_component(there.iso2, year)
    stops = {*_STOP_YEARS, suggested_year(home.iso2, there.iso2), view.first_year}
    return {
        "year": year,
        "home": home.name,
        "home_place": home.place,
        "there": there.name,
        "there_place": there.place,
        "theme": country_theme_key(there.iso2),
        "scene": photo or country_scene_component(there.iso2),
        "modern_photo": photo is None,
        "amount": exact_text(amount, home.current_era),
        "home_then": estimate_text(trip.amount_then, trip.era),
        "home_money": local_text(trip.era.plural),
        "money_changed": trip.era.code != home.current_era.code,
        "exchanged_then": estimate_text(journey.exchanged_then, journey.era),
        "worth_today": estimate_text(journey.exchanged_then_today, there.current_era),
        "exchanged_today": estimate_text(view.exchanged_now, there.current_era),
        "insight": reach_text(view.reach),
        "today_year": journey.today_year,
        "missing_year": view.missing_year,
        "first_year": view.first_year,
        "previous": step(year - 1),
        "next": step(year + 1),
        "stops": [item for target in sorted(stops - {None}) if (item := step(target))],
        "url": trip_in_year_url(home.iso2, there.iso2, amount, year=year),
        "picture_url": trip_in_year_url(
            home.iso2, there.iso2, amount, year=year, name="trip_in_year_picture"
        ),
        "home_story_url": trip_url(home.iso2, year, amount, direction=DIRECTION_NOW, to=there.iso2),
    }


def build_trip_in_year_picture(view: TripInYear) -> SharePicture:
    trip, journey = view.trip, view.journey
    there = journey.country
    profile = country_theme_profile(there.iso2)
    photo = period_photo(there.iso2, trip.year)
    money = exact_text(trip.amount_now, trip.country.current_era)
    return SharePicture(
        kicker=f"{local_name(there.name)}, {trip.year}",
        title=_("My %(money)s trip, had I gone in %(year)s") % {"money": money, "year": trip.year},
        figure=estimate_text(journey.exchanged_then, journey.era),
        lines=(
            _("As much as %(estimate_text)s buys there now.")
            % {"estimate_text": estimate_text(journey.exchanged_then_today, there.current_era)},
            reach_text(view.reach),
        ),
        footnote=_("An estimate from yearly prices and rates. Cultural Currency Converter"),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=there.current_era.code,
        photo=photo_file(photo) if photo else None,
        photo_caption=f"{local_text(photo.place)}, {local_text(photo.dated)}. {photo.creator}, {photo.licence}"
        if photo
        else "",
    )
