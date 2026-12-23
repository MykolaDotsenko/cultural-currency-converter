"""Words for "Is it enough?". Levels come from `enough.py`; this file only says them plainly."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format

from apps.common.number_text import plain_amount
from apps.countries.models import Currency
from apps.countries.scene_presentation import city_scene_component, country_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.models import TypicalPriceCategory
from apps.culture.price_list import build_price_groups, price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateQuote
from apps.exchange.enough import MAX_DAYS, EnoughAnswer, EnoughLevel
from apps.exchange.usual_day import MoneyRange, UsualDay, join_words
from apps.exchange.usual_day_presentation import range_text

# Stays offered as one tap beside a short answer.
QUICK_STAYS = (1, 3, 7, 14)
LEVEL_WORDS: Mapping[EnoughLevel, str] = {
    EnoughLevel.NOT_ENOUGH: "Not enough",
    EnoughLevel.TIGHT: "Tight",
    EnoughLevel.MODERATE: "Moderate",
    EnoughLevel.COMFORTABLE: "Comfortable",
}
LEVEL_NOTES: Mapping[EnoughLevel, str] = {
    EnoughLevel.NOT_ENOUGH: "Even the cheap version of this day costs more.",
    EnoughLevel.TIGHT: "It works in cheaper places, not in dear ones.",
    EnoughLevel.MODERATE: "This day is paid for in dearer places too.",
    EnoughLevel.COMFORTABLE: "This day is paid for, and at least half as much is left over.",
}


def level_text(level: EnoughLevel | None) -> str:
    return LEVEL_WORDS[level] if level is not None else ""


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def stay_text(answer: EnoughAnswer) -> str:
    days = _plural(answer.days, "day", "days")
    return days if answer.people == 1 else f"{days} and {answer.people} people"


def day_items_text(day: UsualDay) -> str:
    return join_words([item.text(day.count(item)) for item in day.items])


def lasts_text(answer: EnoughAnswer) -> str:
    """How many such days the money covers, from dear days to cheap ones."""

    if answer.lasts is None:
        return ""
    dear, cheap = answer.lasts
    who = "" if answer.people == 1 else f" for {answer.people} people"
    if cheap == 0:
        return f"It does not cover one such day{who}."
    if dear > MAX_DAYS:
        return f"It covers more than a year of such days{who}."
    if cheap > MAX_DAYS:
        return f"It covers {_plural(dear, 'such day', 'such days')} or more{who}."
    if dear == cheap:
        return f"It covers about {_plural(cheap, 'such day', 'such days')}{who}."
    if dear == 0:
        return f"It covers {_plural(cheap, 'such day', 'such days')} at most{who}."
    return f"It covers about {dear} to {cheap} such days{who}."


def enough_url(
    *,
    amount: Decimal,
    currency_code: str,
    there: str,
    days: int,
    people: int,
    aside: Decimal = Decimal(0),
    day: UsualDay | None = None,
    name: str = "is_it_enough",
) -> str:
    query: dict[str, object] = {
        "amount": plain_amount(amount).replace("\u00a0", ""),
        "currency": currency_code,
        "there": there,
        "days": days,
        "people": people,
    }
    if aside:
        query["aside"] = plain_amount(aside).replace("\u00a0", "")
    if day is not None:
        query |= day.counts
    return f"{reverse(name)}?{urlencode(query)}"


def _scale(answer: EnoughAnswer, money: Currency, rate: Decimal) -> list[dict[str, object]]:
    """The four levels with the sums where they begin, for the whole stay."""

    def limit(level: EnoughLevel) -> str:
        amount = (answer.total_for(level) or Decimal(0)) / rate
        return range_text(MoneyRange(amount, amount), money.code, minor_units=money.minor_units)

    tight, moderate, comfortable = (
        limit(level) for level in (EnoughLevel.TIGHT, EnoughLevel.MODERATE, EnoughLevel.COMFORTABLE)
    )
    spans = {
        EnoughLevel.NOT_ENOUGH: f"below {tight}",
        EnoughLevel.TIGHT: f"from {tight}",
        EnoughLevel.MODERATE: f"above {moderate}",
        EnoughLevel.COMFORTABLE: f"above {comfortable}",
    }
    return [
        {
            "level": level.value,
            "word": LEVEL_WORDS[level],
            "span": span,
            "is_answer": level is answer.level,
        }
        for level, span in spans.items()
    ]


def build_enough_component(
    answer: EnoughAnswer,
    *,
    city: PricedCity,
    home: Currency,
    amount: Decimal,
    aside: Decimal,
    quote: RateQuote,
    stale: bool,
    prices: Mapping[str, TypicalPriceContext],
) -> dict[str, object]:
    there = city.currency
    same_money = home.code == there.code
    rate = quote.rate

    def both(value: MoneyRange) -> tuple[str, str]:
        local = range_text(value, there.code, minor_units=there.minor_units)
        if same_money:
            return local, ""
        return range_text(value.times(1 / rate), home.code, minor_units=home.minor_units), local

    share = answer.per_person_per_day
    have, have_local = both(MoneyRange(share, share))
    cost, cost_local = both(answer.cost.total) if answer.cost.lines else ("", "")
    country = city.city.country
    room = prices.get(TypicalPriceCategory.LODGING)
    link = {
        "amount": amount,
        "currency_code": home.code,
        "there": city.token,
        "days": answer.days,
        "people": answer.people,
        "aside": aside,
        "day": answer.cost.day,
    }
    url = enough_url(**link)
    return {
        "stays": [
            {
                "days": days,
                "label": _plural(days, "day", "days"),
                "url": enough_url(**link | {"days": days}),
                "is_current": days == answer.days,
            }
            for days in sorted({*QUICK_STAYS, answer.days})
        ],
        "level": answer.level.value if answer.level else "",
        "word": level_text(answer.level),
        "note": LEVEL_NOTES[answer.level] if answer.level else "",
        "stay": stay_text(answer),
        "people": answer.people,
        "city": city.city.name,
        "country_code": country.iso2,
        "theme": country_theme_key(country.iso2),
        "scene": city_scene_component(country.iso2, city.city.slug)
        or country_scene_component(country.iso2),
        "currency_code": there.code,
        "amount": f"{plain_amount(amount)} {home.code}",
        "aside": f"{plain_amount(aside)} {home.code}" if aside else "",
        "have": have,
        "have_local": have_local,
        "cost": cost,
        "cost_local": cost_local,
        "lasts": lasts_text(answer),
        "scale": _scale(answer, home, rate) if answer.level else [],
        "day": day_items_text(answer.cost.day),
        "lines": [
            {
                "label": item.text(answer.cost.day.count(item)),
                **dict(zip(("sum", "local"), both(line), strict=True)),
            }
            for item, _price, line in answer.cost.lines
        ],
        "missing": join_words([item.many for item in answer.cost.missing]),
        "room": {
            "text": f"{price_amounts_text(room)} {room.currency_code}",
            "home": ""
            if same_money
            else both(MoneyRange(room.amount_low, room.amount_high or room.amount_low))[0],
            "detail": room.detail,
            "source_name": room.source_name,
            "source_url": room.source_url,
        }
        if room is not None
        else None,
        "price_groups": build_price_groups([price for _item, price, _line in answer.cost.lines]),
        "rate": None
        if same_money
        else {
            "pair": f"{home.code} to {there.code}",
            "date": date_format(quote.effective_date, "j M Y"),
            "source": ", ".join(key.upper() for key in quote.provider_keys),
        },
        "stale": stale,
        "url": url,
        "picture_url": enough_url(**link, name="is_it_enough_picture"),
    }


def build_enough_picture(component: dict[str, object]) -> SharePicture:
    profile = country_theme_profile(str(component["country_code"]))
    rate = component["rate"]
    note = f"Rate of {rate['date']}. " if isinstance(rate, dict) else ""
    aside = component["aside"]
    covers = f"Besides {aside} set aside." if aside else "Your hotel and flights are not counted."
    return SharePicture(
        kicker="Is it enough?",
        title=f"{component['amount']} for {component['stay']} in {component['city']}:",
        figure=str(component["word"]),
        lines=(f"A day of {component['day']} costs {component['cost']}.", covers),
        footnote=f"{note}Everyday prices, not a promise. Cultural Currency",
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=str(component["currency_code"]),
    )
