"""Words and pictures for the lists of cities. Their order comes from `further.py`."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.common.country_text import country_in_sentence, in_place, local_name
from apps.common.counts import cities_text, join_words
from apps.common.data_text import local_text
from apps.common.number_text import bare_amount, group_thousands, plain_amount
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
from apps.exchange.usual_day import MoneyRange
from apps.exchange.usual_day_presentation import range_text

SHOWN_AT_FIRST = 10
_LEFT_OUT_TEXT: Mapping[LeftOut, tuple[str, str]] = {
    LeftOut.NO_PRICE: (
        gettext_lazy("has no checked price for it"),
        gettext_lazy("have no checked price for it"),
    ),
    LeftOut.OTHER_SOURCE: (
        gettext_lazy("has a price from another kind of source"),
        gettext_lazy("have a price from another kind of source"),
    ),
    LeftOut.OLDER: (
        gettext_lazy("has a price more than a year older than the newest one"),
        gettext_lazy("have a price more than a year older than the newest one"),
    ),
    LeftOut.NO_RATE: (
        gettext_lazy("has no exchange rate right now"),
        gettext_lazy("have no exchange rate right now"),
    ),
    LeftOut.NOT_SUGGESTED: (
        gettext_lazy("is in a country at war, and we do not suggest going there"),
        gettext_lazy("are in a country at war, and we do not suggest going there"),
    ),
    LeftOut.NO_PAY: (
        gettext_lazy("has no pay figure of the same kind"),
        gettext_lazy("have no pay figure of the same kind"),
    ),
    LeftOut.TOO_FAST: (
        gettext_lazy("has prices and pay that change too fast to compare"),
        gettext_lazy("have prices and pay that change too fast to compare"),
    ),
}
_BAR_WIDTH = 300


def where_url(*, home: str, item: str, amount: Decimal | None = None, dearer: bool = False) -> str:
    query = {}
    if amount is not None and not dearer:
        query["amount"] = bare_amount(amount)
    query |= {"home": home, "item": item}
    return f"{reverse('where_dearer' if dearer else 'where_further')}?{urlencode(query)}"


def _whole(count: int) -> str:
    return plain_amount(Decimal(count))


def count_text(low: int, high: int) -> str:
    if low == high:
        return _whole(low) if low else _("None")
    return (
        f"{_whole(low)}\u2013{_whole(high)}"
        if low
        else _("Up to %(whole)s") % {"whole": _whole(high)}
    )


def times_text(low: Decimal, high: Decimal) -> str:
    first, last = (group_thousands(f"{value:.1f}".removesuffix(".0")) for value in (low, high))
    return f"{first}\u00d7" if first == last else f"{first}\u2013{last}\u00d7"


def place_bar(low: Decimal, high: Decimal, home: tuple[Decimal, Decimal] | None, top: Decimal):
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


def place_row(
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
        "country_name": place.country.name if city.price.city_slug else _("Whole country"),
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
            rows.append(
                {
                    "text": f"{cities_text(len(names))} {one if len(names) == 1 else many}",
                    "names": ", ".join(map(local_name, names)),
                }
            )
    return rows


def _sources(group: Comparable) -> list[dict[str, str]]:
    seen: dict[str, str] = {}
    for city in sorted(group.cities, key=lambda city: city.name):
        seen.setdefault(city.price.source_name, city.price.source_url)
    return [{"name": name, "url": url} for name, url in seen.items()]


def about_list(group: Comparable, quotes: Iterable[RateQuote], *, stale: bool) -> dict[str, object]:
    quotes = tuple(quotes)
    item = group.item
    return {
        "hint": item.hint,
        "compared": len(group.cities),
        "total": len(group.cities) + sum(map(len, group.left_out.values())),
        "left_out": _left_out(group),
        "sources": _sources(group),
        "oldest": date_format(group.oldest, "SHORT_DATE_FORMAT") if group.oldest else "",
        "newest": date_format(group.newest, "SHORT_DATE_FORMAT") if group.newest else "",
        "rate_date": date_format(min(quote.effective_date for quote in quotes), "SHORT_DATE_FORMAT")
        if quotes
        else "",
        "stale": stale,
    }


def build_where_tabs(current: str, *, home: str = "", item: str = "") -> list[dict[str, object]]:
    """The four lists. A home and a thing already chosen go along; a sum belongs to one list."""

    query = f"?{urlencode({'home': home, 'item': item})}" if home and item else ""
    return [
        {"name": name, "url": reverse(f"where_{key}") + extra, "is_current": key == current}
        for key, name, extra in (
            ("further", _("Goes further"), query),
            ("dearer", _("Costs more"), query),
            ("working_time", _("In working time"), query),
            ("cash", _("Bring cash"), ""),
        )
    ]


def build_item_tabs(chosen: str) -> list[dict[str, object]]:
    return [
        {"key": item.key, "name": item.name, "is_chosen": item.key == chosen}
        for item in ORDERED_ITEMS
    ]


def place_scene(token: str, cities: Mapping[str, PricedCity]) -> dict[str, object]:
    place = cities[token].city
    return {
        "theme": country_theme_key(place.country.iso2),
        "currency_code": cities[token].currency.code,
        "scene": city_scene_component(place.country.iso2, place.slug)
        or country_scene_component(place.country.iso2),
    }


def split_rows(rows: list[dict[str, object]]) -> dict[str, object]:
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
            place_row(city, cities, home=home)
            | {
                "answer": count_text(*counts),
                "bar": place_bar(
                    amount / city.cost.high,
                    amount / city.cost.low,
                    None if city.token == home.token else home_span,
                    scale,
                ),
            }
        )
    counts = top.covered(amount)
    note = _("%(money)s buys %(things)s there.") % {
        "money": money,
        "things": _counted(item.key, *counts),
    }
    if at_home is not None and top.token != home.token:
        note += _(" At home %(name)s it buys %(lower)s.") % {
            "name": in_place(home.city.name),
            "lower": count_text(*at_home).lower(),
        }
    return (
        split_rows(rows)
        | place_scene(top.token, cities)
        | {
            "title": _("Where %(money)s buys the most %(many)s")
            % {"money": money, "many": item.many},
            "place": top.name,
            "note": note,
            "answer_label": item.many,
            "about": about_list(group, quotes, stale=stale),
            "has_home": base is not None,
            "home_name": home.city.name,
            "url": where_url(home=home.token, item=item.key, amount=amount),
        }
    )


def _counted(key: str, low: int, high: int) -> str:
    """ "174\u2013180 coffees", with the noun in the form that the last number asks for."""

    item = ITEMS_BY_KEY[key]
    count, whole = count_text(low, high).lower(), item.text(high)
    if whole.startswith(str(high)):
        return count + whole.removeprefix(str(high))
    # English says "a coffee", so the article makes room for the number.
    return f"{count} {item.one.partition(' ')[2]}"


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
            place_row(row.city, cities, home=home)
            | {
                "answer": times_text(*row.times),
                "surprise": _("But %(one)s costs less than at home.")
                % {"one": ITEMS_BY_KEY[less].one}
                if less
                else "",
                "bar": place_bar(
                    row.city.cost.low,
                    row.city.cost.high,
                    (base.cost.low, base.cost.high) if base else None,
                    scale,
                ),
            }
        )
    component = split_rows(rows) | {
        "title": _("Where %(one)s costs more than %(name)s")
        % {"one": item.one, "name": in_place(home.city.name)},
        "home_name": home.city.name,
        "has_home": base is not None,
        "one": item.one,
        "answer_label": _("home price"),
        "at_home": ""
        if base is None
        else range_text(base.cost, home.currency.code, minor_units=home.currency.minor_units),
        "about": about_list(group, quotes, stale=stale),
        "url": where_url(home=home.token, item=key, dearer=True),
    }
    if found:
        top = found[0]
        low, high = (group_thousands(f"{value:.1f}".removesuffix(".0")) for value in top.times)
        many = low if low == high else _("%(low)s to %(high)s") % {"low": low, "high": high}
        component |= place_scene(top.city.token, cities) | {
            "place": top.city.name,
            "note": _("%(capfirst)s costs %(many)s times as much as %(name)s.")
            % {"capfirst": capfirst(item.one), "many": many, "name": in_place(home.city.name)},
        }
    return component


_CASH_GROUPS = (
    (
        CashLevel.OFTEN,
        gettext_lazy("Often needed"),
        gettext_lazy("Cards do not work everywhere you will want to pay."),
    ),
    (
        CashLevel.SOME,
        gettext_lazy("Carry a little"),
        gettext_lazy("A card covers most things, but not all."),
    ),
    (
        CashLevel.RARE,
        gettext_lazy("A card is enough"),
        gettext_lazy("Cash is rarely needed, and some places refuse it."),
    ),
)


def _cash_reason(profile: CulturalProfile) -> str:
    """The reviewed sentence that speaks of cash; it is the reason the country is here."""

    if profile.cash_level != CashLevel.OFTEN and "cash" in profile.summary.lower():
        return local_text(profile.summary)
    return local_text(profile.cash_usage or profile.summary)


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
                "checked": date_format(profile.verified_at, "SHORT_DATE_FORMAT"),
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
