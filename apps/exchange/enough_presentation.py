"""Words for "Is it enough?". Levels come from `enough.py`; this file only says them plainly."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.common.country_text import local_name
from apps.common.counts import days_text, join_words, people_text, such_days_text
from apps.common.number_text import bare_amount, plain_amount
from apps.common.rate_sources import rate_sources_text
from apps.countries.models import Currency
from apps.countries.scene_presentation import city_scene_component, country_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.daily_allowance import DailyAllowance
from apps.culture.models import TypicalPriceCategory
from apps.culture.price_list import build_price_groups, price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateQuote
from apps.exchange.enough import MAX_DAYS, EnoughAnswer, EnoughLevel
from apps.exchange.usual_day import DAY_ITEMS, DayItem, MoneyRange, UsualDay
from apps.exchange.usual_day_presentation import range_text
from apps.exchange.yardsticks import SIMPLE_MEALS, YardAnswer, YardLevel

# Stays offered as one tap beside a short answer.
QUICK_STAYS = (1, 3, 7, 14)
LEVEL_WORDS: Mapping[EnoughLevel, str] = {
    EnoughLevel.NOT_ENOUGH: gettext_lazy("Not enough"),
    EnoughLevel.TIGHT: gettext_lazy("Tight"),
    EnoughLevel.MODERATE: gettext_lazy("Moderate"),
    EnoughLevel.COMFORTABLE: gettext_lazy("Comfortable"),
}
LEVEL_NOTES: Mapping[EnoughLevel, str] = {
    EnoughLevel.NOT_ENOUGH: gettext_lazy("Even the cheap version of this day costs more."),
    EnoughLevel.TIGHT: gettext_lazy("It works in cheaper places, not in dear ones."),
    EnoughLevel.MODERATE: gettext_lazy("This day is paid for in dearer places too."),
    EnoughLevel.COMFORTABLE: gettext_lazy(
        "This day is paid for, and at least half as much is left over."
    ),
}

YARD_WORDS: Mapping[YardLevel, str] = {
    YardLevel.NOT_ENOUGH: LEVEL_WORDS[EnoughLevel.NOT_ENOUGH],
    YardLevel.SIMPLE: gettext_lazy("Enough for simple days"),
    YardLevel.WORK_TRIP: gettext_lazy("Enough"),
}
_BURGER = next(item for item in DAY_ITEMS if item.key == "burger")


def level_text(level: EnoughLevel | None) -> str:
    return LEVEL_WORDS[level] if level is not None else ""


def _simple_day_text(yard: YardAnswer, day: UsualDay) -> str:
    """The lower mark in words, such as "3 Big Macs and 2 rides"."""

    besides = [item.text(day.count(item)) for item, _price, _cost in yard.counted]
    return join_words([_BURGER.text(SIMPLE_MEALS), *besides])


def yard_note(yard: YardAnswer, day: UsualDay) -> str:
    simple = _simple_day_text(yard, day)
    match yard.level:
        case YardLevel.NOT_ENOUGH:
            return _("Even %(simple)s a day cost more.") % {"simple": simple}
        case YardLevel.SIMPLE:
            return _(
                "It covers %(simple)s a day. That is %(percent)s%% of what Finland allows its "
                "people for food and small costs on such a day of a work trip."
            ) % {"simple": simple, "percent": yard.percent_of_work_trip}
        case _:
            return _(
                "It covers food and small costs as Finland allows them to its people "
                "on a work trip."
            )


def yard_basis(simple: str, work_trip: str) -> str:
    return _(
        "A simple day costs one person %(simple)s, a day at the work-trip level %(work_trip)s."
    ) % {"simple": simple, "work_trip": work_trip}


def left_out_text(items: tuple[DayItem, ...]) -> str:
    if not items:
        return ""
    return _("Not counted, because we have no checked price: %(things)s.") % {
        "things": join_words([item.many for item in items])
    }


def stay_words(days: int, people: int) -> str:
    length = days_text(days)
    if people == 1:
        return length
    return _("%(days)s and %(people)s") % {"days": length, "people": people_text(people)}


def stay_text(answer: EnoughAnswer) -> str:
    return stay_words(answer.days, answer.people)


def day_items_text(day: UsualDay) -> str:
    return join_words([item.text(day.count(item)) for item in day.items])


def lasts_text(answer: EnoughAnswer) -> str:
    """How many such days the money covers, from dear days to cheap ones."""

    if answer.lasts is None:
        return ""
    dear, cheap = answer.lasts
    who = (
        "" if answer.people == 1 else _(" for %(people)s") % {"people": people_text(answer.people)}
    )
    if cheap == 0:
        return _("It does not cover one such day%(who)s.") % {"who": who}
    if dear > MAX_DAYS:
        return _("It covers more than a year of such days%(who)s.") % {"who": who}
    if cheap > MAX_DAYS:
        return _("It covers %(plural)s or more%(who)s.") % {
            "plural": such_days_text(dear),
            "who": who,
        }
    if dear == cheap:
        return _("It covers about %(plural)s%(who)s.") % {
            "plural": such_days_text(cheap),
            "who": who,
        }
    if dear == 0:
        return _("It covers %(plural)s at most%(who)s.") % {
            "plural": such_days_text(cheap),
            "who": who,
        }
    return _("It covers about %(dear)s to %(such_days)s%(who)s.") % {
        "dear": dear,
        "such_days": such_days_text(cheap),
        "who": who,
    }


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
        "amount": bare_amount(amount),
        "currency": currency_code,
        "there": there,
        "days": days,
        "people": people,
    }
    if aside:
        query["aside"] = bare_amount(aside)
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
        EnoughLevel.NOT_ENOUGH: _("below %(tight)s") % {"tight": tight},
        EnoughLevel.TIGHT: _("from %(tight)s") % {"tight": tight},
        EnoughLevel.MODERATE: _("above %(moderate)s") % {"moderate": moderate},
        EnoughLevel.COMFORTABLE: _("above %(comfortable)s") % {"comfortable": comfortable},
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


def _yard_scale(yard: YardAnswer, money: Currency, rate: Decimal) -> list[dict[str, object]]:
    def limit(level: YardLevel) -> str:
        amount = yard.total_for(level) / rate
        return range_text(MoneyRange(amount, amount), money.code, minor_units=money.minor_units)

    simple, work_trip = limit(YardLevel.SIMPLE), limit(YardLevel.WORK_TRIP)
    spans = {
        YardLevel.NOT_ENOUGH: _("below %(tight)s") % {"tight": simple},
        YardLevel.SIMPLE: _("from %(tight)s") % {"tight": simple},
        YardLevel.WORK_TRIP: _("from %(tight)s") % {"tight": work_trip},
    }
    return [
        {
            "level": level.value,
            "word": YARD_WORDS[level],
            "span": span,
            "is_answer": level is yard.level,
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
    yard: YardAnswer | None = None,
    allowance: DailyAllowance | None = None,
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
    level = answer.level.value if answer.level else ""
    word, note = level_text(answer.level), LEVEL_NOTES[answer.level] if answer.level else ""
    scale = _scale(answer, home, rate) if answer.level else []
    listed = [price for _item, price, _line in answer.cost.lines]
    marks: dict[str, object] | None = None
    if yard is not None and allowance is not None:
        level, word = yard.level.value, YARD_WORDS[yard.level]
        note = yard_note(yard, answer.cost.day)
        scale = _yard_scale(yard, home, rate)
        listed = [yard.burger, *(price for _item, price, _line in yard.counted)]

        def one(value: Decimal) -> dict[str, str]:
            return dict(zip(("sum", "local"), both(MoneyRange(value, value)), strict=True))

        marks = {
            "simple": one(yard.simple),
            "work_trip": one(yard.work_trip),
            "basis": yard_basis(one(yard.simple)["sum"], one(yard.work_trip)["sum"]),
            "food_simple": one(yard.burger.amount_low * SIMPLE_MEALS),
            "food_work_trip": one(yard.allowance),
            "burgers": _BURGER.text(SIMPLE_MEALS),
            "lines": [
                {
                    "label": item.text(answer.cost.day.count(item)),
                    "simple": one(line.low),
                    "work_trip": one(line.high),
                }
                for item, _price, line in yard.counted
            ],
            "left_out": left_out_text(yard.left_out),
            "allowance": f"{plain_amount(allowance.amount)} EUR",
            "year": str(allowance.year),
            "for_the_city": allowance.for_the_city,
            "source_name": allowance.source_name,
            "source_url": allowance.source_url,
        }
    return {
        "marks": marks,
        "country": country.name,
        "stays": [
            {
                "days": days,
                "label": days_text(days),
                "url": enough_url(**link | {"days": days}),
                "is_current": days == answer.days,
            }
            for days in sorted({*QUICK_STAYS, answer.days})
        ],
        "level": level,
        "word": word,
        "note": note,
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
        "scale": scale,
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
        "price_groups": build_price_groups(listed),
        "rate": None
        if same_money
        else {
            "pair": _("%(code)s to %(code_2)s") % {"code": home.code, "code_2": there.code},
            "date": date_format(quote.effective_date, "SHORT_DATE_FORMAT"),
            "source": rate_sources_text(quote.provider_keys),
        },
        "stale": stale,
        "url": url,
        "picture_url": enough_url(**link, name="is_it_enough_picture"),
    }


def build_enough_picture(component: dict[str, object]) -> SharePicture:
    profile = country_theme_profile(str(component["country_code"]))
    rate = component["rate"]
    note = _("Rate of %(rate)s. ") % {"rate": rate["date"]} if isinstance(rate, dict) else ""
    aside = component["aside"]
    covers = (
        _("Besides %(aside)s set aside.") % {"aside": aside}
        if aside
        else _("Your hotel and flights are not counted.")
    )
    marks = component["marks"]
    basis = (
        str(marks["basis"])
        if isinstance(marks, dict)
        else _("A day of %(component)s costs %(component_2)s.")
        % {"component": component["day"], "component_2": component["cost"]}
    )
    return SharePicture(
        kicker=_("Is it enough?"),
        title=_("%(component)s for %(component_2)s in %(component_3)s:")
        % {
            "component": component["amount"],
            "component_2": component["stay"],
            "component_3": local_name(str(component["city"])),
        },
        figure=str(component["word"]),
        lines=(
            basis,
            covers,
        ),
        footnote=_("%(note)sEveryday prices, not a promise. Cultural Currency Converter")
        % {"note": note},
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=str(component["currency_code"]),
    )
