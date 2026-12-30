"""What `/prices/` and `/prices/<thing>/` say."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from datetime import date

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.common.country_text import local_name
from apps.countries.models import Currency
from apps.culture.price_list import price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.exchange.thing_prices import THINGS, PlacePrice, Thing, ThingPrices
from apps.exchange.usual_day_presentation import range_text

# Places most readers can judge a price by. Search results show the first two or three.
_FAMILIAR = ("JP:tokyo", "GB:london", "FR:paris", "US:new-york", "IT:rome", "PL:warsaw")


def thing_url(thing: Thing) -> str:
    return reverse("thing_prices", args=(thing.slug,))


def _place_name(row: PlacePrice) -> str:
    place = row.place.city
    return local_name(place.country.name if row.is_national else place.name)


def _local(row: PlacePrice) -> str:
    return f"{price_amounts_text(row.price)} {row.price.currency_code}"


def _where_text(found: ThingPrices) -> str:
    count = len(found.everywhere)
    if found.all_national:
        text = ngettext("in %(count)s country", "in %(count)s countries", count)
    elif any(row.is_national for row in found.everywhere):
        # Cities and whole countries in one list.
        text = ngettext("in %(count)s place", "in %(count)s places", count)
    else:
        text = ngettext("in %(count)s city", "in %(count)s cities", count)
    return text % {"count": count}


def _seen_text(found: ThingPrices) -> str:
    first, last = (date_format(day, "YEAR_MONTH_FORMAT") for day in found.seen)
    return first if first == last else f"{first} \u2013 {last}"


def _examples(found: ThingPrices) -> str:
    by_token = {row.place.token: row for row in found.rows}
    rows = [by_token[token] for token in _FAMILIAR if token in by_token]
    rows += [row for row in found.rows if row not in rows]
    return ", ".join(f"{_place_name(row)} {_local(row)}" for row in rows[:3])


def _row(row: PlacePrice, own: Currency) -> dict[str, object]:
    return {
        "token": row.place.token,
        "name": _place_name(row),
        "country": "" if row.is_national else local_name(row.place.city.country.name),
        "url": reverse(
            "country_money_profile", kwargs={"country_code": row.place.city.country.iso2}
        )
        if row.is_national
        else reverse(
            "city_money_profile",
            kwargs={
                "country_code": row.place.city.country.iso2,
                "city_slug": row.place.city.slug,
            },
        ),
        "detail": row.price.detail,
        "local": _local(row),
        "own": range_text(row.own, own.code, minor_units=own.minor_units)
        if row.own is not None and row.price.currency_code != own.code
        else "",
    }


def build_thing_component(
    found: ThingPrices, *, own: Currency, rates_as_of: date | None, uses_averages: bool
) -> dict[str, object]:
    thing = found.thing
    sources: dict[str, str] = {}
    for row in found.everywhere:
        sources.setdefault(row.price.source_name, row.price.source_url)
    ends = None
    if found.in_order_of_price and found.rows[0].own and found.rows[-1].own:
        ends = {
            name: {
                "place": _place_name(row),
                "price": range_text(row.own, own.code, minor_units=own.minor_units),
            }
            for name, row in (("least", found.rows[0]), ("most", found.rows[-1]))
            if row.own is not None
        }
    return {
        "slug": thing.slug,
        "heading": thing.heading,
        "where": _where_text(found),
        "hint": thing.item.hint,
        "examples": _examples(found),
        "ends": ends,
        "in_order_of_price": found.in_order_of_price,
        "own_code": own.code,
        "rows": [_row(row, own) for row in found.rows],
        "others": [_row(row, own) for row in found.others],
        "seen": _seen_text(found),
        "rates_as_of": date_format(rates_as_of, "SHORT_DATE_FORMAT") if rates_as_of else "",
        "uses_averages": uses_averages,
        "sources": [{"name": name, "url": url} for name, url in sorted(sources.items())],
        "further_url": f"{reverse('where_further')}?item={thing.item.key}"
        if thing.is_alike
        else "",
    }


def build_thing_links(chosen: str = "") -> list[dict[str, object]]:
    return [
        {"name": thing.item.name, "url": thing_url(thing), "is_current": slug == chosen}
        for slug, thing in THINGS.items()
    ]


def build_things_overview(found: Iterable[ThingPrices]) -> list[dict[str, object]]:
    return [
        {
            "heading": item.thing.heading,
            "url": thing_url(item.thing),
            "where": _where_text(item),
            "examples": _examples(item),
        }
        for item in found
    ]


def things_with_prices(categories: Collection[str]) -> list[dict[str, str]]:
    """From the guide of one city to the same thing everywhere."""

    return [
        {"name": str(thing.item.name), "url": thing_url(thing)}
        for thing in THINGS.values()
        if thing.item.category in categories
    ]


def price_examples(prices: Iterable[TypicalPriceContext]) -> str:
    """Three things of one city in a few words: what a person who searches for its prices reads."""

    names = {thing.item.category: thing.item.name for thing in THINGS.values()}
    known = [price for price in prices if price.category in names]
    # The city's own prices first, then those of the whole country.
    known.sort(key=lambda price: (not price.city_slug, list(names).index(price.category)))
    return ", ".join(
        f"{names[price.category]} {price_amounts_text(price)} {price.currency_code}"
        for price in known[:3]
    )


def description(component: Mapping[str, object]) -> str:
    return _("%(examples)s. Checked prices %(where)s, each with its date and source.") % {
        "examples": component["examples"],
        "where": component["where"],
    }
