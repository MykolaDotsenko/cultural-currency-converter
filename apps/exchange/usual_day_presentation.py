from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _

from apps.common.country_text import in_place, local_name
from apps.common.counts import join_words
from apps.common.number_text import group_thousands
from apps.common.rate_sources import rate_sources_text
from apps.countries.scene_presentation import city_scene_component, country_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.price_list import build_price_groups
from apps.exchange.domain import RateQuote
from apps.exchange.usual_day import (
    DayDifference,
    MoneyRange,
    PlaceDay,
    PricedDay,
    UsualDay,
)


def usual_day_url(day: UsualDay, tokens: Sequence[str], *, name: str = "usual_day") -> str:
    """The address of one answer: the counts, then home, the destination and any further places."""

    home, there, *also = tokens
    query: list[tuple[str, object]] = [("home", home), ("there", there)]
    query += [("also", token) for token in also]
    query += list(day.counts.items())
    return f"{reverse(name)}?{urlencode(query)}"


def _step(value: Decimal, minor_units: int) -> Decimal:
    """Sums of price ranges are rough, so they keep whole units, or tenths when very small."""

    if value < 10 and minor_units:
        return Decimal("0.1")
    return Decimal(1).scaleb(max(value.adjusted() - 2, 0))


def _number(value: Decimal, step: Decimal) -> str:
    text = f"{value.quantize(step, rounding=ROUND_HALF_UP):f}"
    return group_thousands(text.removesuffix(".0") if "." in text else text)


def range_text(amount: MoneyRange, code: str, *, minor_units: int) -> str:
    # Both ends share the coarser step, unless that would swallow a small lower end.
    high_step = _step(amount.high, minor_units)
    low_step = high_step if amount.low >= 4 * high_step else _step(amount.low, minor_units)
    low, high = _number(amount.low, low_step), _number(amount.high, high_step)
    return f"{low} {code}" if low == high else f"{low}\u2013{high} {code}"


def day_text(priced: PricedDay) -> str:
    return join_words([item.text(priced.day.count(item)) for item in priced.items])


def _difference_text(priced: PricedDay, other: PlaceDay) -> str:
    home, there = priced.home.place.name, other.place.name
    match priced.difference(other):
        case DayDifference.LOWER:
            return _(
                "In the prices we have, even the dear version of this day %(there)s costs less "
                "than the cheap one %(home)s."
            ) % {"there": in_place(there), "home": in_place(home)}
        case DayDifference.HIGHER:
            return _(
                "In the prices we have, even the cheap version of this day %(there)s costs more "
                "than the dear one %(home)s."
            ) % {"there": in_place(there), "home": in_place(home)}
        case DayDifference.OVERLAP:
            return _("The two sums meet or overlap, so it depends on where you go in each city.")
        case _:
            return _("No exchange rate right now, so each city keeps its own money.")


def _place(priced: PricedDay, item: PlaceDay) -> dict[str, object]:
    home, place = priced.home.place, item.place

    def pair(amount: MoneyRange) -> tuple[str, str]:
        local = range_text(amount, place.currency_code, minor_units=place.minor_units)
        converted = item.at_home(amount)
        if converted is None or place.currency_code == home.currency_code:
            return local, ""
        return range_text(converted, home.currency_code, minor_units=home.minor_units), local

    total, local_total = pair(item.total)
    week, _local_week = pair(item.total.times(7))
    _slug = place.token.partition(":")[2]
    return {
        "token": place.token,
        "name": place.name,
        "country_name": place.country_name,
        "country_code": place.country_code,
        "currency_code": place.currency_code,
        "theme": country_theme_key(place.country_code),
        "scene": city_scene_component(place.country_code, _slug)
        or country_scene_component(place.country_code),
        "total": total,
        "local_total": local_total,
        "week": week,
        "lines": [dict(zip(("sum", "local"), pair(line), strict=True)) for line in item.lines],
        "difference": "" if item is priced.home else _difference_text(priced, item),
        "price_groups": build_price_groups(
            [place.prices[entry.category] for entry in priced.items]
        ),
    }


def build_usual_day_component(
    priced: PricedDay, quotes: Sequence[RateQuote], *, stale: bool
) -> dict[str, object]:
    day, home = priced.day, _place(priced, priced.home)
    others = [_place(priced, item) for item in priced.others]
    there = others[0]
    tokens = [home["token"], *(item["token"] for item in others)]
    for index, item in enumerate(others[1:], start=2):
        rest = [token for token in tokens[1:] if token != tokens[index]]
        item["beside_url"] = usual_day_url(day, [tokens[0], tokens[index], *rest])
    return {
        "day": day_text(priced),
        "home": home,
        "there": there,
        "also": others[1:],
        "lines": [
            {
                "label": item.text(day.count(item)),
                "home": home["lines"][index],
                "there": there["lines"][index],
            }
            for index, item in enumerate(priced.items)
        ],
        "price_groups": [group for item in (home, *others) for group in item["price_groups"]],
        "left_out": [
            {
                "item": item.many,
                "cities": join_words(
                    [
                        local_name(place.place.name)
                        for place in (priced.home, *priced.others)
                        if item.category not in place.place.prices
                    ]
                ),
            }
            for item in priced.left_out
        ],
        "rates": [
            {
                "pair": _("%(base_currency)s to %(quote_currency)s")
                % {"base_currency": quote.base_currency, "quote_currency": quote.quote_currency},
                "date": date_format(quote.effective_date, "SHORT_DATE_FORMAT"),
                "source": rate_sources_text(quote.provider_keys),
            }
            for quote in quotes
        ],
        "stale": stale,
        "counts": day.counts,
        "url": usual_day_url(day, tokens),
        "picture_url": usual_day_url(day, tokens, name="usual_day_picture"),
        "swap_url": usual_day_url(day, [tokens[1], tokens[0], *tokens[2:]]),
    }


def build_usual_day_picture(component: dict[str, object]) -> SharePicture:
    home, there = component["home"], component["there"]
    profile = country_theme_profile(there["country_code"])
    dates = {rate["date"] for rate in component["rates"]}
    rate_note = (
        _("Rate of %(join_words)s. ") % {"join_words": join_words(sorted(dates))} if dates else ""
    )
    figure = there["total"]
    # Without a rate the two sums stand in two currencies; the picture then says both plainly.
    return SharePicture(
        kicker=_("My usual day, there"),
        title=_("My ordinary day costs %(home)s %(home_2)s. %(there)s:")
        % {
            "home": home["total"],
            "home_2": in_place(home["name"]),
            "there": capfirst(in_place(there["name"])),
        },
        figure=figure,
        lines=(
            _("The same day: %(component)s.") % {"component": component["day"]},
            *((there["local_total"],) if there["local_total"] else ()),
        ),
        footnote=_(
            "%(rate_note)sEveryday prices, not a full budget: no hotel, no rent. Cultural Currency Converter"
        )
        % {"rate_note": rate_note},
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=there["currency_code"],
    )


def result_day_component(priced: PricedDay) -> dict[str, object]:
    """The starting day beside a finished conversion, with a way to make it one's own."""

    home, there = _place(priced, priced.home), _place(priced, priced.others[0])
    return {
        "day": day_text(priced),
        "home": home,
        "there": there,
        "url": f"{reverse('usual_day')}?"
        + urlencode({"home": home["token"], "there": there["token"]}),
        "feel_url": ""
        if home["currency_code"] == there["currency_code"]
        else f"{reverse('money_feel')}?"
        + urlencode({"home": home["token"], "there": there["token"]}),
    }
