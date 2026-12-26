"""What we say when a question is clear and the answer is not ours to give.

Showing the prices of another city, or of another thing, as if they were the answer is worse than
no answer. So the gap is named first, and only then what we do have.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from django.utils.translation import gettext as _

from apps.common.country_text import in_place, local_name, of_place
from apps.culture.price_list import price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.exchange.ask import About, Asked
from apps.exchange.ask_answers import Link, ask_url
from apps.exchange.ask_places import UNLISTED_COUNTRIES, shown_name
from apps.exchange.ask_things import thing_name
from apps.exchange.city_prices import PricedCity
from apps.exchange.price_check import CHECK_ITEMS

# Answered from the prices of one city, so another city has to be named as another city.
_BY_CITY = frozenset({About.ENOUGH, About.DAY, About.USUAL, About.COMPARE})
_ABOUT_A_THING = frozenset({About.PRICE, About.USUAL})


@dataclass(frozen=True, slots=True)
class Gap:
    title: str
    detail: str
    # The nearest thing we can show, named for what it is.
    link: Link | None = None
    rows_title: str = ""
    rows: tuple[tuple[str, str, str], ...] = ()


def has_gap(asked: Asked) -> bool:
    if asked.named in UNLISTED_COUNTRIES:
        return True
    if asked.about in _ABOUT_A_THING and asked.thing:
        return True
    return bool(asked.named) and asked.about in _BY_CITY


def gap_url(asked: Asked) -> str:
    """The address of the gap. It holds what was understood, so the way on keeps every number."""

    return ask_url(
        asked.about,
        place=asked.place,
        named=asked.named,
        thing=asked.thing,
        other=asked.other,
        amount=asked.amount,
        currency=asked.currency if asked.amount is not None else "",
        days=asked.days,
        people=asked.people,
    )


def _checked_prices(
    city: PricedCity | None, prices: Mapping[str, TypicalPriceContext]
) -> tuple[tuple[str, str, str], ...]:
    if city is None:
        return ()
    return tuple(
        (
            str(item.name),
            f"{price_amounts_text(price)} {price.currency_code}",
            ask_url(About.PRICE, place=city.token, item=item.key),
        )
        for item in CHECK_ITEMS
        if (price := prices.get(item.category)) is not None
    )


def build_gap(
    asked: Asked,
    *,
    country_name: str,
    city: PricedCity | None,
    other: PricedCity | None,
    prices: Mapping[str, TypicalPriceContext],
    onward: str,
    worth: str,
    rate: Link | None = None,
) -> Gap:
    """``onward`` is the page for the nearest city, ``worth`` the named sum in its money.

    ``rate`` leads to the money of a country without a guide.
    """

    name = local_name(shown_name(asked.named))
    if asked.named in UNLISTED_COUNTRIES or (name and not asked.country):
        beside = rate
        if other is not None:
            beside = Link(
                _("What a day %(place)s costs") % {"place": in_place(other.city.name)},
                ask_url(About.DAY, place=other.token),
            )
        return Gap(
            _("%(name)s is not in our list yet.") % {"name": name},
            _("We answer only for places we have checked. We never show another country instead."),
            beside,
        )

    here = city.city.name if city else ""
    asked_place = here if asked.city or not asked.country else country_name
    if asked.about in _ABOUT_A_THING and asked.thing:
        thing = thing_name(asked.thing)
        if not thing:
            title = _("We have no checked price for that yet.")
        elif asked_place and not name:
            title = _("%(thing)s %(place)s: no checked price yet.") % {
                "thing": thing,
                "place": in_place(asked_place),
            }
        else:
            title = _("%(thing)s: no checked price yet.") % {"thing": thing}
        rows = _checked_prices(city, prices)
        detail = [_("We do not guess.")]
        if worth:
            detail.append(worth)
        if name and here:
            detail.append(
                _("%(name)s has no prices here yet, so these are from %(city)s.")
                % {"name": name, "city": of_place(here)}
            )
        return Gap(
            title,
            " ".join(detail),
            rows_title=_("Checked %(place)s") % {"place": in_place(here)} if rows else "",
            rows=rows,
        )

    return Gap(
        _("%(name)s has no prices here yet.") % {"name": name},
        _("Another city of the same country can cost much more or much less."),
        Link(_("See %(place)s instead") % {"place": local_name(here)}, onward)
        if here and onward
        else None,
    )
