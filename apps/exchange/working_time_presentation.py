"""Words for prices in working time. The rules and the order come from `working_time.py`."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.common.country_text import in_place
from apps.common.counts import join_words
from apps.culture.hourly_pay import HOURS_WORKED, SOURCE_NAME, SOURCE_URL, PayTable
from apps.culture.money_history import MoneyHistory
from apps.exchange.city_prices import PricedCity
from apps.exchange.further_presentation import (
    about_list,
    place_bar,
    place_row,
    place_scene,
    split_rows,
)
from apps.exchange.price_check import CheckItem, price_ends
from apps.exchange.usual_day import MoneyRange
from apps.exchange.usual_day_presentation import range_text
from apps.exchange.working_time import PastWork, WorkTime, least_work, past_burger

_HOUR = 60
# Up to here minutes are easier to compare than hours and minutes.
_IN_MINUTES = 120
# A smaller change is within what one price or one survey can move.
_CHANGE_WORTH_SAYING = Decimal("1.25")


def _whole(minutes: Decimal) -> int:
    return max(int(minutes.to_integral_value(rounding=ROUND_HALF_UP)), 1)


def _clock(minutes: int) -> str:
    if minutes < _IN_MINUTES:
        return _("%(minutes)s min") % {"minutes": minutes}
    hours, rest = divmod(minutes, _HOUR)
    if not rest:
        return _("%(hours)s h") % {"hours": hours}
    return _("%(hours)s h %(minutes)s min") % {"hours": hours, "minutes": rest}


def work_text(cost: MoneyRange) -> str:
    """ "15 min", "12–18 min" or "1 h 50 min – 2 h 10 min", ready for a narrow column."""

    low, high = _whole(cost.low), _whole(cost.high)
    if low == high:
        return _clock(low)
    if high < _IN_MINUTES:
        return _("%(low)s–%(high)s min") % {"low": low, "high": high}
    return f"{_clock(low)} \u2013 {_clock(high)}"


def spoken_work(cost: MoneyRange) -> str:
    """The same inside a sentence: "15 minutes"."""

    low, high = _whole(cost.low), _whole(cost.high)
    if high >= _IN_MINUTES:
        return work_text(cost)
    count = str(low) if low == high else f"{low}\u2013{high}"
    return ngettext("%(count)s minute", "%(count)s minutes", high) % {"count": count}


def working_time_url(*, home: str, item: str) -> str:
    return f"{reverse('where_working_time')}?{urlencode({'home': home, 'item': item})}"


def _past_text(past: PastWork | None) -> str:
    if past is None:
        return ""
    return _("In %(year)s it took %(before)s.") % {
        "year": past.year,
        "before": _clock(_whole(past.minutes)),
    }


def _change_text(pasts: Mapping[str, PastWork], one: str) -> str:
    """The country where work for the same thing changed most, in one sentence."""

    def size(name: str) -> Decimal:
        ratio = pasts[name].until_minutes / pasts[name].minutes
        return max(ratio, 1 / ratio)

    if not pasts or size(name := max(sorted(pasts), key=size)) < _CHANGE_WORTH_SAYING:
        return ""
    past = pasts[name]
    before, after = (MoneyRange(value, value) for value in (past.minutes, past.until_minutes))
    return _(
        "The biggest change is %(place)s: %(one)s took %(before)s of work in %(year)s "
        "and %(after)s in %(until)s."
    ) % {
        "place": in_place(name),
        "year": past.year,
        "one": one,
        "before": spoken_work(before),
        "until": past.until_year,
        "after": spoken_work(after),
    }


def _pay_text(work: WorkTime, token: str, cities: Mapping[str, PricedCity]) -> str:
    pay = work.pay[token]
    return range_text(
        MoneyRange(pay.amount, pay.amount),
        pay.currency_code,
        minor_units=cities[token].currency.minor_units,
    )


def build_working_time(
    item: CheckItem,
    work: WorkTime,
    *,
    home: PricedCity,
    cities: Mapping[str, PricedCity],
    table: PayTable,
    history: MoneyHistory,
) -> dict[str, object] | None:
    ordered = least_work(work.group)
    if len(ordered) < 2:
        return None
    base, first, last = work.group.city(home.token), ordered[0], ordered[-1]
    scale = last.cost.high
    home_span = None if base is None else (base.cost.low, base.cost.high)
    rows, pasts = [], {}
    for city in ordered:
        country_code = cities[city.token].city.country.iso2
        past = (
            past_burger(country_code, table=table, history=history)
            if item.key == "burger"
            else None
        )
        if past is not None:
            pasts[city.name] = past
        price = range_text(
            MoneyRange(*price_ends(city.price)),
            city.price.currency_code,
            minor_units=city.price.currency_minor_units,
        )
        rows.append(
            place_row(city, cities, home=home)
            | {
                "answer": work_text(city.cost),
                "local": _("%(price)s · an hour pays %(pay)s")
                % {"price": price, "pay": _pay_text(work, city.token, cities)},
                "own": "",
                "surprise": _past_text(past),
                "bar": place_bar(
                    city.cost.low,
                    city.cost.high,
                    None if city.token == home.token else home_span,
                    scale,
                ),
            }
        )
    note = _("%(first)s of average pay. %(last_place)s it takes %(last)s.") % {
        "first": spoken_work(first.cost),
        "last_place": _upper_first(in_place(last.name)),
        "last": spoken_work(last.cost),
    }
    if base is not None and base.token not in (first.token, last.token):
        note += _(" At home %(name)s it takes %(work)s.") % {
            "name": in_place(home.city.name),
            "work": spoken_work(base.cost),
        }
    shown = [work.pay[city.token] for city in ordered]
    years = sorted({pay.year for pay in shown})
    about = about_list(work.group, (), stale=False)
    about["pay_years"] = join_words(years)
    # Several cities of one country name it once.
    for key, applies in (
        ("everyone", lambda pay: pay.hours_of_everyone),
        ("worked", lambda pay: pay.country_code in HOURS_WORKED),
    ):
        about[key] = list(
            dict.fromkeys(
                cities[city.token].city.country.name
                for city in ordered
                if applies(work.pay[city.token])
            )
        )
    about["pay_source"] = {"name": SOURCE_NAME, "url": SOURCE_URL}
    return (
        split_rows(rows)
        | place_scene(first.token, cities)
        | {
            "title": _("Where %(one)s takes the least work") % {"one": item.one},
            "place": first.name,
            "note": note,
            "answer_label": _("of work"),
            "one": item.one,
            "about": about,
            "has_home": base is not None,
            "has_past": bool(pasts),
            "change": _change_text(pasts, str(item.one)),
            "home_name": home.city.name,
            "at_home": "" if base is None else work_text(base.cost),
            "url": working_time_url(home=home.token, item=item.key),
        }
    )


def _upper_first(text: str) -> str:
    return text[:1].upper() + text[1:]
