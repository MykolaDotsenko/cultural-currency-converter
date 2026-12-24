"""One public page per currency: what its name means, how it began and a fact worth retelling."""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from django.db import DatabaseError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.country_text import local_name, local_order, of_place
from apps.countries.models import Currency
from apps.countries.scene_presentation import country_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.currency_stories import (
    SPOKEN_NAMES,
    CurrencyPlace,
    currency_stories,
    places_using,
    story_url,
)
from apps.culture.time_machine_presentation import currency_time_link

logger = logging.getLogger("cultural_currency.culture")


def _chosen_place(places: tuple[CurrencyPlace, ...], wanted: str) -> CurrencyPlace | None:
    """The country a reader came from, otherwise a different one each day for shared money."""

    if not places:
        return None
    asked = next((place for place in places if place.iso2 == wanted.upper()), None)
    return asked or places[timezone.localdate().toordinal() % len(places)]


@require_GET
def currency_story(request: HttpRequest, currency_code: str) -> HttpResponse:
    code = currency_code.upper()
    try:
        currency = Currency.objects.filter(code=code).first()
        if currency is None:
            raise Http404("There is no story for this currency.")
        stories = currency_stories((code,))[code]
        places = places_using(currency, timezone.localdate())
    except DatabaseError:
        logger.exception("Currency story unavailable", extra={"culture.currency": code})
        return render(request, "pages/currency_story.html", {"unavailable": True}, status=503)

    place = _chosen_place(places, request.GET.get("place", ""))
    context: dict[str, object] = {
        "currency": currency,
        "stories": stories,
        "places": places,
        "in_use": currency.is_active,
        "others": [
            {
                "code": other,
                "name": local_name(name),
                "url": story_url(other),
                "current": other == code,
            }
            for other, name in sorted(SPOKEN_NAMES.items(), key=lambda item: local_order(item[1]))
        ],
    }
    if place is not None:
        scene = country_scene_component(place.iso2)
        context |= {
            "place": place,
            "theme": country_theme_key(place.iso2),
            "scene": scene,
            "time_link": currency_time_link(place.iso2, code),
            "pair_url": reverse(
                "currency_pair",
                kwargs={"base": "usd" if code == "EUR" else "eur", "quote": code.lower()},
            ),
            "pair_from": "USD" if code == "EUR" else "EUR",
            "converter_url": (
                f"{reverse('converter')}?"
                + urlencode(
                    {
                        "load": "1",
                        "destination_country": place.iso2,
                        "destination_currency": code,
                    }
                )
            ),
        }
        context["social_preview"] = {
            "url": request.build_absolute_uri(
                reverse("currency_picture", kwargs={"currency_code": code})
            ),
            "alt": _("The story of the %(name)s") % {"name": of_place(stories.name)},
        }
    return render(request, "pages/currency_story.html", context)
