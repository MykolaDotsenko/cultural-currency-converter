from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.common.data_text import local_text
from apps.countries.scene_presentation import country_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture, can_draw
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.family_sum import FamilySum
from apps.culture.period_photos import period_photo, period_photo_component
from apps.culture.time_machine import estimate_text, exact_text, shilling_text
from apps.culture.time_machine_presentation import factor_text, trip_url
from apps.culture.trip_in_year_presentation import photo_file


def family_sum_url(country: str, year: int, amount: Decimal) -> str:
    query = {"country": country, "year": year, "amount": f"{amount.normalize():f}"}
    return f"{reverse('family_sum')}?{urlencode(query)}"


def shared_family_url(token: str, *, name: str = "shared_family_sum") -> str:
    return f"{reverse(name)}?{urlencode({'t': token})}"


def build_family_sum_component(family: FamilySum) -> dict[str, object]:
    trip, words = family.trip, family.words
    country, era = trip.country, trip.era
    photo = period_photo_component(country.iso2, trip.year)
    changed = era.code != country.current_era.code
    return {
        "country": country.name,
        "place": country.place,
        "country_code": country.iso2,
        "year": trip.year,
        "amount_value": f"{trip.amount_then:f}",
        "theme": country_theme_key(country.iso2),
        "scene": photo or country_scene_component(country.iso2),
        "modern_photo": photo is None,
        "photo_caption": photo["landmark"] if photo else "",
        "currency_code": country.current_era.code,
        "then": exact_text(trip.amount_then, era),
        "now": estimate_text(trip.amount_now, country.current_era),
        "today_year": trip.today_year,
        "factor": factor_text(trip.price_factor),
        "money": local_text(era.plural),
        "money_changed": changed,
        "money_note": local_text(era.note) if changed else "",
        "spelled": shilling_text(trip.amount_then) if era.shillings else "",
        "caution": local_text(country.caution) if trip.year < country.caution_before else "",
        "whose": words.whose,
        "story": words.story,
        "picture_words": can_draw(words.whose) and can_draw(words.story),
        "url": family_sum_url(country.iso2, trip.year, trip.amount_then),
        "time_machine_url": trip_url(country.iso2, trip.year, trip.amount_then),
    }


def build_family_sum_picture(family: FamilySum) -> SharePicture:
    trip, words = family.trip, family.words
    country = trip.country
    profile = country_theme_profile(country.iso2)
    photo = period_photo(country.iso2, trip.year)
    then = exact_text(trip.amount_then, trip.era)
    drawable = can_draw(words.whose) and can_draw(words.story)
    whose = words.whose if drawable else ""
    story = words.story if drawable else ""
    return SharePicture(
        kicker=f"{local_name(country.name)}, {trip.year}",
        title=f"{whose}: {then}"
        if whose
        else _("A sum our family remembers: %(then)s") % {"then": then},
        figure=estimate_text(trip.amount_now, country.current_era),
        lines=(_("is about what it buys in today’s shops."), *((story,) if story else ())),  # noqa: RUF001
        footnote=_("An estimate from yearly shop prices. Cultural Currency Converter"),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=country.current_era.code,
        photo=photo_file(photo) if photo else None,
        photo_caption=f"{local_text(photo.place)}, {local_text(photo.dated)}. {photo.creator}, {photo.licence}"
        if photo
        else "",
    )
