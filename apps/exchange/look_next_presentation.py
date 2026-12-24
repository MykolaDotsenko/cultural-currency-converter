"""Words, photographs and links for the places suggested after a conversion."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _

from apps.common.country_text import in_place, local_name, of_place
from apps.common.number_text import group_thousands
from apps.countries.scene_presentation import place_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.price_list import price_amounts_text
from apps.exchange.city_prices import PricedCity
from apps.exchange.look_next import PricePair, Reason, Suggestion
from apps.exchange.usual_day import DAY_ITEMS
from apps.exchange.usual_day_presentation import range_text

_ONE_OF = {item.category: item.one for item in DAY_ITEMS}


def _unbroken(amount: str) -> str:
    """Keep "5.50 to 9.31 EUR" on one line: no break at the dash or before the currency."""

    return amount.replace("\u2013", "\u2060\u2013\u2060").replace(" ", "\u00a0")


def _price_text(pair: PricePair, here: PricedCity) -> str:
    there, code = pair.there, pair.there.currency_code
    theirs = _unbroken(f"{price_amounts_text(there)} {code}")
    if pair.here.currency_code == code:
        ours = _unbroken(f"{price_amounts_text(pair.here)} {code}")
    else:
        rough = range_text(pair.here_amount, code, minor_units=there.currency_minor_units)
        ours = _("about %(unbroken)s") % {"unbroken": _unbroken(rough)}
    what = capfirst(_ONE_OF[pair.category])
    return _("%(what)s costs less: %(theirs)s there, %(ours)s %(name)s.") % {
        "what": what,
        "theirs": theirs,
        "ours": ours,
        "name": in_place(here.city.name),
    }


def _reason_text(item: Suggestion, *, here: PricedCity, there: PricedCity) -> str:
    if item.price is not None:
        return _price_text(item.price, here)
    money = (
        _("You pay with the same money there: %(name)s.") % {"name": local_name(here.currency.name)}
        if there.currency.code == here.currency.code
        else _("The money there: %(name)s.") % {"name": local_name(there.currency.name)}
    )
    if item.reason is Reason.NEAR and item.distance is not None:
        kilometres = group_thousands(str(max(round(item.distance, -1), 10)))
        return _("About %(kilometres)s km from %(name)s in a straight line. %(money)s") % {
            "kilometres": kilometres,
            "name": of_place(here.city.name),
            "money": money,
        }
    return money


def build_look_next_component(
    suggestions: Sequence[Suggestion],
    *,
    here: PricedCity,
    cities: dict[str, PricedCity],
    amount: Decimal,
    source_currency: str,
) -> list[dict[str, object]]:
    places = []
    for item in suggestions:
        there = cities[item.place.token]
        country = there.city.country
        evidence = (
            [
                {
                    "label": f"{price.scope_label}, {date_format(price.observed_at, 'SHORT_DATE_FORMAT')}",
                    "url": price.source_url,
                }
                for price in (item.price.there, item.price.here)
            ]
            if item.price is not None
            else []
        )
        query = {
            "amount": format(amount, "f"),
            "source_currency": source_currency,
            "left_destination": here.token,
            "right_destination": there.token,
        }
        places.append(
            {
                "kind": item.reason.value,
                "name": there.city.name,
                "country_name": country.name,
                "theme": country_theme_key(country.iso2),
                "scene": place_scene_component(country.iso2, there.city.slug),
                "reason": _reason_text(item, here=here, there=there),
                "evidence": evidence,
                "label": _("Compare %(name)s and %(name_2)s")
                % {"name": local_name(here.city.name), "name_2": local_name(there.city.name)},
                "url": f"{reverse('destination_comparison')}?{urlencode(query)}",
            }
        )
    return places
