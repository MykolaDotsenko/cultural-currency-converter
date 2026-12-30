"""Every piece of reviewed English data that a page shows, with the forms it needs in a sentence.

``manage.py content_messages`` writes them into ``locale/content``. A test seeds the data and fails
when a piece has no Ukrainian text, so new data cannot appear half translated.
"""

from __future__ import annotations

from collections.abc import Iterator

from apps.common.country_text import IN_PLACE, OF_PLACE
from apps.countries.backdrops import COUNTRY_BACKDROPS
from apps.countries.currency_list import new_currencies
from apps.countries.gallery import COUNTRY_GALLERIES, TOPIC_LABELS
from apps.countries.models import City, Country, Currency
from apps.countries.theme_profiles import COUNTRY_THEME_PROFILES
from apps.countries.travel_notice import TRAVEL_NOTICES
from apps.culture.cash import load_cash
from apps.culture.currency_stories import SPOKEN_NAMES
from apps.culture.models import (
    CulturalProfile,
    PublicHolidayObservation,
    StoryMoment,
    TypicalPrice,
)
from apps.culture.period_photos import PERIOD_PHOTOS
from apps.culture.pictures import all_pictures
from apps.culture.rate_history import RATE_COUNTRIES
from apps.exchange.ask_places import OTHER_PLACE_NAMES, UNLISTED_COUNTRIES
from apps.media.curated import CURATED_MEDIA

_PROFILE_FIELDS = (
    "summary",
    "payment_customs",
    "cash_usage",
    "tipping",
    "atm_notes",
    "dcc_warning",
)


def _names() -> Iterator[tuple[str, str]]:
    places = {
        *Country.objects.filter(is_active=True).values_list("name", flat=True),
        *City.objects.filter(is_active=True).values_list("name", flat=True),
        *(country.name for country in RATE_COUNTRIES.values()),
    }
    for name in sorted(places):
        yield from (("", name), (IN_PLACE, name), (OF_PLACE, name))
    # Named only as "not in our list yet" or "no guide yet", which needs no other form.
    unlisted = {*OTHER_PLACE_NAMES.values(), *(name for name, _ in UNLISTED_COUNTRIES.values())}
    for name in sorted(unlisted - places):
        yield "", name
    money = {
        *Currency.objects.values_list("name", flat=True),
        *SPOKEN_NAMES.values(),
        *(era.name for country in RATE_COUNTRIES.values() for era in country.eras),
    }
    # The converter alone names this money, and never inside a sentence.
    listed = {currency.name for currency in new_currencies()}
    for name in sorted(money - listed):
        yield from (("", name), (OF_PLACE, name))
    for name in sorted(listed):
        yield "", name
    for areas in Country.objects.filter(is_active=True).values_list("region", "subregion"):
        yield from (("", area) for area in areas)


def _texts() -> Iterator[str]:
    for label, detail in TypicalPrice.objects.order_by("category", "label").values_list(
        "label", "detail"
    ):
        yield from (label, detail)
    for profile in CulturalProfile.objects.order_by("country__iso2"):
        yield from (getattr(profile, field) for field in _PROFILE_FIELDS)
    for title, summary in StoryMoment.objects.order_by("pk").values_list("title", "summary"):
        yield from (title, summary)
    # The name of a bank stays as it is. Only "in Japanese" after it is a word of ours.
    for column in ("source_name", "second_source_name"):
        names = StoryMoment.objects.order_by(column).values_list(column, flat=True).distinct()
        yield from (name for name in names if ", in " in name)
    yield from PublicHolidayObservation.objects.order_by("name").values_list("name", flat=True)
    holidays = PublicHolidayObservation.objects.order_by("source_name")
    yield from holidays.values_list("source_name", flat=True).distinct()
    for country in RATE_COUNTRIES.values():
        yield country.caution
        for era in country.eras:
            yield from (era.plural, era.template, era.note)
    yield from TOPIC_LABELS.values()
    for code, profile in COUNTRY_THEME_PROFILES.items():
        yield from (profile.atmosphere, *profile.editorial_cues[:1])
        if code in COUNTRY_BACKDROPS:
            yield COUNTRY_BACKDROPS[code].landmark
        for photo in COUNTRY_GALLERIES.get(code, ()):
            yield from (photo.title, photo.alt)
    for picture in all_pictures():
        yield from (picture.title, picture.when, picture.alt, picture.fact, picture.source_name)
    for street in PERIOD_PHOTOS:
        yield from (street.place, street.dated)
    for media in CURATED_MEDIA.values():
        yield from (media.title, media.alt_text, media.caption)
    for notice in TRAVEL_NOTICES.values():
        yield from (notice.title, notice.detail, notice.holidays)
    for cash in load_cash().values():
        yield cash.remark
        yield from (source.name for source in cash.sources)


def content_messages() -> tuple[tuple[str, str], ...]:
    """Each message once, as (context, English text)."""

    found = dict.fromkeys(_names())
    found |= dict.fromkeys(("", text) for text in _texts())
    # A bare number, a year or a price pattern such as "€{}" reads the same everywhere.
    return tuple(
        (context, text)
        for context, text in found
        if "{}" in text or any(letter.isalpha() for letter in text)
    )
