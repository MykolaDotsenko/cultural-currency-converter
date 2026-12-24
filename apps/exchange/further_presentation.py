"""Words and pictures for the lists of cities. Their order comes from `further.py`."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst

from apps.common.country_text import country_in_sentence
from apps.common.number_text import plain_amount
from apps.countries.models import Country
from apps.countries.scene_presentation import (
    city_scene_component,
    country_scene_component,
)
from apps.countries.theme_profiles import country_theme_key
from apps.culture.models import CashLevel, CulturalProfile
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateQuote
from apps.exchange.further import (
    ORDERED_ITEMS,
    CityPrice,
    Comparable,
    Dearer,
    LeftOut,
    costs_less,
    dearer_than_home,
    goes_furthest,
)
from apps.exchange.price_check import ITEMS_BY_KEY, price_ends
from apps.exchange.usual_day import MoneyRange, join_words
from apps.exchange.usual_day_presentation import range_text

SHOWN_AT_FIRST = 10
_LEFT_OUT_TEXT: Mapping[LeftOut, tuple[str, str]] = {
    LeftOut.NO_PRICE: ("has no checked price for it", "have no checked price for it"),
    LeftOut.OTHER_SOURCE: (
        "has a price from another kind of source",
        "have a price from another kind of source",
    ),
    LeftOut.OLDER: (
        "has a price more than a year older than the newest one",
        "have a price more than a year older than the newest one",
    ),
    LeftOut.NO_RATE: (
        "has no exchange rate right now",
        "have no exchange rate right now",
    ),
    LeftOut.NOT_SUGGESTED: (
        "is in a country at war, and we do not suggest going there",
        "are in a country at war, and we do not suggest going there",
    ),
}
_BAR_WIDTH = 300


def where_url(*, home: str, item: str, amount: Decimal | None = None, dearer: bool = False) -> str:
    query = {}
    if amount is not None and not dearer:
        query["amount"] = plain_amount(amount).replace("\u00a0", "")
    query |= {"home": home, "item": item}
    return f"{reverse('where_dearer' if dearer else 'where_further')}?{urlencode(query)}"


def _whole(count: int) -> str:
    return plain_amount(Decimal(count))


def count_text(low: int, high: int) -> str:
    if low == high:
        return _whole(low) if low else "None"
    return f"{_whole(low)}\u2013{_whole(high)}" if low else f"Up to {_whole(high)}"


def times_text(low: Decimal, high: Decimal) -> str:
    first, last = (f"{value:.1f}".removesuffix(".0") for value in (low, high))
    return f"{first}\u00d7" if first == last else f"{first}\u2013{last}\u00d7"


def _bar(low: Decimal, high: Decimal, home: tuple[Decimal, Decimal] | None, top: Decimal):
    """One range on a line that starts at zero, over the same range at home."""

    def place(value: Decimal) -> int:
        return int((_BAR_WIDTH * min(value, top) / top).to_integral_value(rounding=ROUND_HALF_UP))

    def span(first: Decimal, last: Decimal) -> dict[str, int]:
        start, end = place(first), place(last)
        # A single price is a short mark, wide enough to be seen and never past the edge.
        width = max(end - start, 5)
        return {"start": min(start, _BAR_WIDTH - width), "width": width}

    return {
        "width": _BAR_WIDTH,
        "here": span(low, high),
        "home": span(*home) if home else None,
    }


def _row(
    city: CityPrice, cities: Mapping[str, PricedCity], *, home: PricedCity
) -> dict[str, object]:
    place = cities[city.token].city
    # Sums worked out from several prices carry cents that say nothing here.
    local = range_text(
        MoneyRange(*price_ends(city.price)),
        city.price.currency_code,
        minor_units=city.price.currency_minor_units,
    )
    own = range_text(city.cost, home.currency.code, minor_units=home.currency.minor_units)
    return {
        "token": city.token,
        "name": city.name,
        "country_name": place.country.name if city.price.city_slug else "Whole country",
        "theme": country_theme_key(place.country.iso2),
        "url": reverse("city_money_profile", args=(place.country.iso2, place.slug)),
        "is_home": city.token == home.token,
        "local": local,
        "own": "" if city.price.currency_code == home.currency.code else own,
        "source_url": city.price.source_url,
    }


def _left_out(group: Comparable) -> list[dict[str, object]]:
    rows = []
    for reason, (one, many) in _LEFT_OUT_TEXT.items():
        if names := group.left_out.get(reason, ()):
            subject = "1 city" if len(names) == 1 else f"{len(names)} cities"
            rows.append(
                {
                    "text": f"{subject} {one if len(names) == 1 else many}",
                    "names": ", ".join(names),
                }
            )
    return rows


def _sources(group: Comparable) -> list[dict[str, str]]:
    seen: dict[str, str] = {}
    for city in sorted(group.cities, key=lambda city: city.name):
        seen.setdefault(city.price.source_name, city.price.source_url)
    return [{"name": name, "url": url} for name, url in seen.items()]


def _about(group: Comparable, quotes: Iterable[RateQuote], *, stale: bool) -> dict[str, object]:
    quotes = tuple(quotes)
    item = group.item
    return {
        "hint": item.hint,
        "compared": len(group.cities),
        "total": len(group.cities) + sum(map(len, group.left_out.values())),
        "left_out": _left_out(group),
        "sources": _sources(group),
        "oldest": date_format(group.oldest, "j M Y") if group.oldest else "",
        "newest": date_format(group.newest, "j M Y") if group.newest else "",
        "rate_date": date_format(min(quote.effective_date for quote in quotes), "j M Y")
        if quotes
        else "",
        "stale": stale,
    }


def build_where_tabs(current: str, *, home: str = "", item: str = "") -> list[dict[str, object]]:
    """The three lists. A home and a thing already chosen go along; a sum belongs to one list."""

    query = f"?{urlencode({'home': home, 'item': item})}" if home and item else ""
    return [
        {"name": name, "url": reverse(f"where_{key}") + extra, "is_current": key == current}
        for key, name, extra in (
            ("further", "Goes further", query),
            ("dearer", "Costs more", query),
            ("cash", "Bring cash", ""),
        )
    ]


def build_item_tabs(chosen: str) -> list[dict[str, object]]:
    return [
        {"key": item.key, "name": item.name, "is_chosen": item.key == chosen}
        for item in ORDERED_ITEMS
    ]


def _scene(token: str, cities: Mapping[str, PricedCity]) -> dict[str, object]:
    place = cities[token].city
    return {
        "theme": country_theme_key(place.country.iso2),
        "currency_code": cities[token].currency.code,
        "scene": city_scene_component(place.country.iso2, place.slug)
        or country_scene_component(place.country.iso2),
    }


def _split(rows: list[dict[str, object]]) -> dict[str, object]:
    # Hiding one or two would cost more than it saves.
    cut = SHOWN_AT_FIRST if len(rows) > SHOWN_AT_FIRST + 2 else len(rows)
    return {"rows": rows[:cut], "more": rows[cut:]}


def build_furthest(
    group: Comparable,
    amount: Decimal,
    *,
    home: PricedCity,
    cities: Mapping[str, PricedCity],
    quotes: Iterable[RateQuote],
    stale: bool,
) -> dict[str, object] | None:
    ordered = goes_furthest(group)
    if len(ordered) < 2:
        return None
    item, base, top = group.item, group.city(home.token), ordered[0]
    money = f"{plain_amount(amount)} {home.currency.code}"
    at_home = None if base is None else base.covered(amount)
    scale = max(amount / city.cost.low for city in ordered)
    home_span = None if base is None else (amount / base.cost.high, amount / base.cost.low)
    rows = []
    for city in ordered:
        counts = city.covered(amount)
        rows.append(
            _row(city, cities, home=home)
            | {
                "answer": count_text(*counts),
                "bar": _bar(
                    amount / city.cost.high,
                    amount / city.cost.low,
                    None if city.token == home.token else home_span,
                    scale,
                ),
            }
        )
    counts = top.covered(amount)
    note = f"{money} buys {count_text(*counts).lower()} {_plural(item.key, counts[1])} there."
    if at_home is not None and top.token != home.token:
        note += f" At home in {home.city.name} it buys {count_text(*at_home).lower()}."
    return (
        _split(rows)
        | _scene(top.token, cities)
        | {
            "title": f"Where {money} buys the most {item.many}",
            "place": top.name,
            "note": note,
            "answer_label": item.many,
            "about": _about(group, quotes, stale=stale),
            "has_home": base is not None,
            "home_name": home.city.name,
            "url": where_url(home=home.token, item=item.key, amount=amount),
        }
    )


def _plural(key: str, count: int) -> str:
    item = ITEMS_BY_KEY[key]
    return item.one.partition(" ")[2] if count == 1 else item.many


def build_dearer(
    groups: Mapping[str, Comparable],
    key: str,
    *,
    home: PricedCity,
    cities: Mapping[str, PricedCity],
    quotes: Iterable[RateQuote],
    stale: bool,
) -> dict[str, object]:
    """Cities where one thing costs more than at home, and what costs less there."""

    group = groups[key]
    item, base = group.item, group.city(home.token)
    found: tuple[Dearer, ...] = dearer_than_home(group, home.token)
    others = {name: other for name, other in groups.items() if name != key}
    rows = []
    scale = max((row.city.cost.high for row in found), default=Decimal(1))
    for row in found:
        less = costs_less(row.city.token, home.token, others)
        rows.append(
            _row(row.city, cities, home=home)
            | {
                "answer": times_text(*row.times),
                "surprise": f"But {ITEMS_BY_KEY[less].one} costs less than at home."
                if less
                else "",
                "bar": _bar(
                    row.city.cost.low,
                    row.city.cost.high,
                    (base.cost.low, base.cost.high) if base else None,
                    scale,
                ),
            }
        )
    component = _split(rows) | {
        "title": f"Where {item.one} costs more than in {home.city.name}",
        "home_name": home.city.name,
        "has_home": base is not None,
        "one": item.one,
        "answer_label": "home price",
        "at_home": ""
        if base is None
        else range_text(base.cost, home.currency.code, minor_units=home.currency.minor_units),
        "about": _about(group, quotes, stale=stale),
        "url": where_url(home=home.token, item=key, dearer=True),
    }
    if found:
        top = found[0]
        low, high = (f"{value:.1f}".removesuffix(".0") for value in top.times)
        many = low if low == high else f"{low} to {high}"
        component |= _scene(top.city.token, cities) | {
            "place": top.city.name,
            "note": f"{capfirst(item.one)} costs {many} times as much as in {home.city.name}.",
        }
    return component


_CASH_GROUPS = (
    (CashLevel.OFTEN, "Often needed", "Cards do not work everywhere you will want to pay."),
    (CashLevel.SOME, "Carry a little", "A card covers most things, but not all."),
    (CashLevel.RARE, "A card is enough", "Cash is rarely needed, and some places refuse it."),
)


def _cash_reason(profile: CulturalProfile) -> str:
    """The reviewed sentence that speaks of cash; it is the reason the country is here."""

    if profile.cash_level != CashLevel.OFTEN and "cash" in profile.summary.lower():
        return profile.summary
    return profile.cash_usage or profile.summary


def _cash_hero(often: list[Country], *, day: date) -> dict[str, object] | None:
    """The countries that need cash most, with the photograph of another one of them each day."""

    if not often:
        return None
    country = often[day.toordinal() % len(often)]
    money = country.currency_links.current(day).primary().select_related("currency").first()
    return {
        "names": join_words([country_in_sentence(country.name) for country in often]),
        "theme": country_theme_key(country.iso2),
        "scene": country_scene_component(country.iso2),
        "currency_code": money.currency.code if money else "",
    }


def build_cash_groups(profiles: Iterable[CulturalProfile], *, day: date) -> dict[str, object]:
    profiles = tuple(profiles)
    often = [profile.country for profile in profiles if profile.cash_level == CashLevel.OFTEN]
    rows: dict[str, list[dict[str, object]]] = {}
    for profile in profiles:
        country = profile.country
        rows.setdefault(profile.cash_level, []).append(
            {
                "name": country.name,
                "url": reverse("country_money_profile", args=(country.iso2,)),
                "reason": _cash_reason(profile),
                "source_name": profile.source_name,
                "source_url": profile.source_url,
                "checked": date_format(profile.verified_at, "j M Y"),
            }
        )
    return {
        "hero": _cash_hero(often, day=day),
        "groups": [
            {"key": level.value, "title": title, "note": note, "rows": rows[level.value]}
            for level, title, note in _CASH_GROUPS
            if level.value in rows
        ],
        "unclear": rows.get("", []),
    }
