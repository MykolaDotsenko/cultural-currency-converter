"""Pictures for links to guides and stories.

Messengers show a link by its picture, and many of them skip WebP and SVG, so each page has a JPEG.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from django.http import Http404, HttpRequest, HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET

from apps.common.country_text import country_in_sentence, local_name
from apps.common.data_text import local_text
from apps.countries.models import Currency
from apps.countries.place_photos import chosen_photo
from apps.countries.share_picture import (
    DEFAULT_INK,
    SharePicture,
    draw_landmark_picture,
    draw_share_picture,
    picture_response,
)
from apps.countries.theme_profiles import country_theme_profile
from apps.culture.city_profile import build_city_money_profile
from apps.culture.country_profile import build_country_money_profile
from apps.culture.currency_stories import currency_stories, places_using
from apps.culture.period_photos import period_photo
from apps.culture.price_list import price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.culture.trip_in_year_presentation import photo_file

_BRAND = gettext_lazy("Cultural Currency Converter")
_YEAR = re.compile(r"[12][0-9]{3}")


def _picture(
    *,
    kicker: str,
    title: str,
    figure: str,
    lines: tuple[str, ...],
    footnote: str,
    currency_code: str,
    country_code: str,
    city_slug: str = "",
) -> HttpResponse:
    profile = country_theme_profile(country_code)
    photo = chosen_photo(country_code, city_slug)
    card = SharePicture(
        kicker=kicker,
        title=title,
        figure=figure,
        lines=lines,
        footnote=footnote,
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=currency_code,
        photo=photo.file if photo else None,
        photo_caption=f"{local_text(photo.title)}. {photo.author_line}" if photo else "",
    )
    return picture_response(draw_share_picture(card), "money-guide.jpg")


def _guide(
    place: str,
    currency_name: str,
    prices: Iterable[TypicalPriceContext],
    *,
    currency_code: str,
    country_code: str,
    city_slug: str = "",
) -> HttpResponse:
    shown = tuple(prices)[:3]
    seen = max((price.observed_at for price in shown), default=None)
    return _picture(
        kicker=_("Money guide"),
        title=_("How money works in"),
        figure=place,
        lines=(
            *(
                f"{price.label}: {price_amounts_text(price)} {price.currency_code}"
                for price in shown
            ),
        )
        or (_("Currency: %(name)s") % {"name": local_name(currency_name)},),
        footnote=_("Prices seen by %(date_format)s. %(BRAND)s")
        % {"date_format": date_format(seen, "SHORT_DATE_FORMAT"), "BRAND": _BRAND}
        if seen
        else _BRAND,
        currency_code=currency_code,
        country_code=country_code,
        city_slug=city_slug,
    )


@require_GET
def country_picture(request: HttpRequest, country_code: str) -> HttpResponse:
    profile = build_country_money_profile(country_code=country_code)
    if profile is None:
        raise Http404("There is no guide to draw.")
    return _guide(
        country_in_sentence(profile.country_name),
        profile.currency_name,
        profile.prices,
        currency_code=profile.currency_code,
        country_code=profile.country_code,
    )


@require_GET
def city_picture(request: HttpRequest, country_code: str, city_slug: str) -> HttpResponse:
    profile = build_city_money_profile(country_code=country_code, city_slug=city_slug)
    if profile is None:
        raise Http404("There is no guide to draw.")
    return _guide(
        local_name(profile.city_name),
        profile.currency_name,
        (price for price in profile.prices if price.city_slug == profile.city_slug),
        currency_code=profile.currency_code,
        country_code=profile.country_code,
        city_slug=profile.city_slug,
    )


@require_GET
def currency_picture(request: HttpRequest, currency_code: str) -> HttpResponse:
    currency = Currency.objects.filter(code=currency_code.upper()).first()
    places = places_using(currency, timezone.localdate()) if currency else ()
    if currency is None or not places:
        raise Http404("There is no story to draw.")
    stories = currency_stories((currency.code,))[currency.code]
    return _picture(
        kicker=_("The story behind the money"),
        title=_("The story of the"),
        figure=local_name(stories.name),
        lines=(stories.lead.title,) if stories.lead else (),
        footnote=_("Every story names its source. %(BRAND)s") % {"BRAND": _BRAND},
        currency_code=currency.code,
        country_code=places[0].iso2,
    )


@require_GET
def landmark_picture(request: HttpRequest, country_code: str) -> HttpResponse:
    """One photograph alone: a street of the asked year when there is one, else the landmark."""

    code = country_code.upper()
    year = request.GET.get("year", "")
    street = period_photo(code, int(year)) if _YEAR.fullmatch(year) else None
    if street is not None:
        file = photo_file(street)
        caption = f"{local_text(street.place)}, {local_text(street.dated)}. {street.creator}, {street.licence}"
    else:
        photo = chosen_photo(code)
        if photo is None:
            raise Http404("There is no photograph of this country.")
        file, caption = photo.file, f"{local_text(photo.title)}. {photo.author_line}"
    return picture_response(draw_landmark_picture(file, caption), "landmark.jpg")


def landmark_picture_url(country_code: str, year: int | None = None) -> str:
    address = reverse("landmark_picture", kwargs={"country_code": country_code})
    return f"{address}?year={year}" if year else address
