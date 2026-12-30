from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.common.country_text import in_place, local_name
from apps.common.data_text import local_text
from apps.countries.scene_presentation import country_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.life_in_money import Life, LifeStop, MoneyChange, shared_ages
from apps.culture.period_photos import PeriodPhoto, period_photo, period_photo_component
from apps.culture.pictures import Picture, find_picture
from apps.culture.time_machine import (
    DIRECTION_NOW,
    estimate_text,
    exact_text,
    rounded,
    shilling_text,
)
from apps.culture.time_machine_presentation import factor_text, trip_url
from apps.culture.trip_in_year_presentation import photo_file

# Pictures of our collection that show the very change.
_CHANGE_PICTURES = {"EUR": "euro-starter-kit", "GBP": "decimal-day"}


def life_url(
    country: str,
    born: int,
    *,
    other: str = "",
    other_born: int | None = None,
    name: str = "life_in_money",
) -> str:
    query: dict[str, object] = {"country": country, "born": born}
    if other and other_born:
        query |= {"other": other, "other_born": other_born}
    return f"{reverse(name)}?{urlencode(query)}"


def age_text(age: int) -> str:
    if age == 0:
        return _("The year of birth")
    return ngettext("Age %(age)s", "Age %(age)s", age) % {"age": age}


def _street(life: Life) -> PeriodPhoto | None:
    """The first street of those years that this person could have walked."""

    streets = (period_photo(life.country.iso2, stop.year) for stop in life.stops)
    return next((photo for photo in streets if photo), None)


def _stop(life: Life, stop: LifeStop) -> dict[str, object]:
    trip = stop.trip
    return {
        "kind": "stop",
        "year": stop.year,
        "age": age_text(stop.age),
        "money": estimate_text(trip.amount_then, trip.era),
        "spelled": shilling_text(trip.amount_then) if trip.era.shillings else "",
        "burger": exact_text(stop.burger, trip.era) if stop.burger else "",
        "url": trip_url(life.country.iso2, stop.year, life.amount, direction=DIRECTION_NOW),
    }


def _change(change: MoneyChange) -> dict[str, object]:
    before, after = change.before, change.after
    note = after.note if before.shillings else before.note
    picture: Picture | None = find_picture(_CHANGE_PICTURES.get(after.code, ""))
    return {
        "kind": "change",
        "year": change.year,
        "age": age_text(change.age),
        "before": local_name(before.name),
        "after": local_name(after.name),
        "same_name": before.name == after.name,
        "note": local_text(note),
        "picture": picture,
    }


def _kept_percent(kept: Decimal) -> str:
    percent = kept * 100
    if percent < 1:
        return _("under 1%")
    return _("only %(percent)s%%") % {"percent": f"{rounded(percent, digits=2, minor_units=0):f}"}


def _drawer(life: Life) -> dict[str, object]:
    drawer = life.drawer
    now = life.country.current_era
    return {
        "amount": exact_text(drawer.amount, drawer.era),
        "year": life.first.year,
        "counts_as": estimate_text(drawer.counts_as, now),
        "new_money": drawer.era.code != now.code,
        "kept": _kept_percent(drawer.kept),
        "grew": drawer.kept >= 1,
    }


def _person(life: Life) -> dict[str, object]:
    country = life.country
    street = _street(life)
    scene = period_photo_component(country.iso2, street.first_year) if street else None
    entries = [_stop(life, stop) for stop in life.stops]
    entries += [_change(change) for change in life.changes]
    # A change of the money stands before the age reached in the same year.
    entries.sort(key=lambda item: (item["year"], item["kind"] == "stop"))
    start_age = life.first.age
    return {
        "country": country.name,
        "code": country.iso2,
        "place": country.place,
        "born": life.born,
        "amount": exact_text(life.amount, country.current_era),
        "today_year": life.today_year,
        "theme": country_theme_key(country.iso2),
        "scene": scene or country_scene_component(country.iso2),
        "modern_photo": scene is None,
        "first_year": life.first.year,
        "first_money": estimate_text(life.first.trip.amount_then, life.first.trip.era),
        "factor": factor_text(life.first.trip.price_factor),
        "before_record": life.before_the_record,
        "start_age": start_age,
        "entries": entries,
        "today_age": life.today_year - life.born,
        "changes": len(life.changes),
        "drawer": _drawer(life),
        "caution": local_text(country.caution) if life.first.year < country.caution_before else "",
    }


def build_life_component(life: Life, other: Life | None = None) -> dict[str, object]:
    component = _person(life)
    query = {"other": other.country.iso2, "other_born": other.born} if other is not None else {}
    component["url"] = life_url(life.country.iso2, life.born, **query)
    component["picture_url"] = life_url(life.country.iso2, life.born, name="life_in_money_picture")
    if other is not None:
        component["other"] = _person(other)
        component["shared"] = [
            {
                "age": age_text(shared.age),
                "one": _stop(life, shared.one),
                "other": _stop(other, shared.other),
            }
            for shared in shared_ages(life, other)
        ]
    return component


def build_life_picture(life: Life) -> SharePicture:
    country, first = life.country, life.first
    profile = country_theme_profile(country.iso2)
    photo = _street(life)
    amount = exact_text(life.amount, country.current_era)
    lines = [
        _("cost in %(year)s what %(amount)s buys now.") % {"year": first.year, "amount": amount},
        factor_text(first.trip.price_factor),
    ]
    return SharePicture(
        kicker=_("The money of one life"),
        title=_("Born %(place)s in %(year)s")
        % {"place": in_place(country.name), "year": life.born},
        figure=estimate_text(first.trip.amount_then, first.trip.era),
        lines=tuple(lines),
        footnote=_("An estimate from yearly shop prices. Cultural Currency Converter"),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=country.current_era.code,
        photo=photo_file(photo) if photo else None,
        photo_caption=f"{local_text(photo.place)}, {local_text(photo.dated)}. {photo.creator}, {photo.licence}"
        if photo
        else "",
    )
