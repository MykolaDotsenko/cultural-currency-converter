"""Conversions for a day when people paid with other money.

A person who picks Germany and 1985 means the money of Germany in 1985. The converter answers in
marks at once and says so (ADR-048). Where no rate of that day exists, the average of the year and
the time machine are the way on.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from datetime import date

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.countries.models import Currency
from apps.culture.rate_history import RATE_COUNTRIES, money_named, rate_years
from apps.culture.rates_through_time import VIEW_PLACES, RateQuestion
from apps.culture.rates_through_time_presentation import rates_url
from apps.culture.time_machine_presentation import country_year_link
from apps.exchange.application import (
    ConverterSubmissionCommand,
    HistoricalSuggestion,
    historical_currency_metadata,
)
from apps.exchange.old_rates import rate_expected, rates_since


def _since_words(source: Currency, destination: Currency, since: date) -> str:
    return _("%(source)s and %(destination)s: rates since %(day)s.") % {
        "source": source.code,
        "destination": destination.code,
        "day": date_format(since, "SHORT_DATE_FORMAT"),
    }


def rates_since_text(source: Currency | None, destination: Currency | None) -> str:
    """How far back a pair goes, in one line."""

    if source is None or destination is None or source == destination:
        return ""
    since = rates_since(
        historical_currency_metadata(source), historical_currency_metadata(destination)
    )
    return "" if since is None else _since_words(source, destination, since)


def _money_of_place(country_code: str, code: str) -> set[str]:
    """Every money of the country, when the chosen one is among them; else only the chosen one."""

    country = RATE_COUNTRIES.get(country_code)
    if country is None or money_named(country, code) is None:
        return {code}
    return {era.code for era in country.eras}


def first_day(
    source: tuple[str, ...], destination: tuple[str, ...]
) -> tuple[date, Currency, Currency] | None:
    """How far back two places go, their older money included. Each is a country and a currency.

    The converter answers in marks for a day of 1986, so the first day of the euro is not the limit.
    """

    sides = [_money_of_place(*side) for side in (source, destination)]
    known = Currency.objects.in_bulk(set().union(*sides), field_name="code")
    ways = []
    for one, other in itertools.product(*sides):
        base, quote = known.get(one), known.get(other)
        if base is None or quote is None or base == quote:
            continue
        money = historical_currency_metadata(base), historical_currency_metadata(quote)
        since = rates_since(*money)
        if since is not None and rate_expected(*money, since):
            ways.append((since, base.code, quote.code))
    if not ways:
        return None
    since, one, other = min(ways)
    return since, known[one], known[other]


def historical_way_out(
    command: ConverterSubmissionCommand,
    suggestions: Sequence[HistoricalSuggestion],
    *,
    amount_text: str,
) -> dict[str, object]:
    """What people paid with that day, the money to use instead, and the same year in prices.

    ``switch`` is there only when a rate is expected for that money. The number stays and the
    money changes, so its label names both: nobody should take 100 markkaa for 100 euros.
    """

    day = command.requested_date
    if day is None:
        return {}
    codes = {"source": command.source_currency, "destination": command.destination_currency}
    codes.update({item.side: item.suggestion.suggested_currency_code for item in suggestions})

    switch, since = None, ""
    if suggestions:
        known = Currency.objects.in_bulk(codes.values(), field_name="code")
        money = [known.get(codes[side]) for side in ("source", "destination")]
        if (
            money[0] is not None
            and money[1] is not None
            and rate_expected(
                historical_currency_metadata(money[0]), historical_currency_metadata(money[1]), day
            )
        ):
            switch = {
                "value": ",".join(
                    f"{item.side}:{item.suggestion.suggested_currency_code}" for item in suggestions
                ),
                "label": _("Convert %(amount)s %(source)s to %(destination)s")
                % {
                    "amount": amount_text,
                    "source": codes["source"],
                    "destination": codes["destination"],
                },
            }
        else:
            since = rates_since_text(money[0], money[1])
    return {
        "then": [item.suggestion for item in suggestions],
        "switch": switch,
        # Old money is known, but its rates start later than the chosen day.
        "since": since,
        "rates_link": year_rates_link(
            command, money=codes["source"] if suggestions else command.source_currency
        ),
        "year_link": country_year_link(command.source_country, day.year)
        or country_year_link(command.destination_country, day.year),
    }


def year_rates_link(command: ConverterSubmissionCommand, *, money: str) -> dict[str, str] | None:
    """The average rate of that year between the two countries, when we hold one."""

    day, home, there = command.requested_date, command.source_country, command.destination_country
    if day is None or home == there or not {home, there} <= RATE_COUNTRIES.keys():
        return None
    years = rate_years(home, there)
    if day.year not in years:
        return None
    question = RateQuestion(
        VIEW_PLACES, home, there, day.year, years.last, command.amount, money=money
    )
    return {
        "href": rates_url(question),
        "label": _("See the average rate of %(year)s") % {"year": day.year},
    }


def money_then_text(
    side: str, *, country: str, money: str, day: str, amount: str, code: str, chosen: str
) -> str:
    """Which money the answer is in, and why not the chosen one. ``day`` may be a whole year."""

    if side == "source":
        text = _(
            "%(country)s, %(day)s. The money then was the %(money)s, so this is "
            "%(amount)s %(code)s, not %(amount)s %(chosen)s."
        )
    else:
        text = _(
            "%(country)s, %(day)s. The money then was the %(money)s, so the answer is in %(code)s."
        )
    return text % {
        "country": local_name(country),
        "money": local_name(money),
        "day": day,
        "amount": amount,
        "code": code,
        "chosen": chosen,
    }


def old_money_notes(
    asked: ConverterSubmissionCommand,
    suggestions: Sequence[HistoricalSuggestion],
    *,
    amount_text: str,
) -> dict[str, object]:
    """Says in one or two sentences which money the answer is in, and why not the chosen one."""

    lines = [
        money_then_text(
            item.side,
            country=item.suggestion.country_name,
            money=item.suggestion.suggested_currency_name,
            day=date_format(item.suggestion.selected_date, "SHORT_DATE_FORMAT"),
            amount=amount_text,
            code=item.suggestion.suggested_currency_code,
            chosen=item.suggestion.selected_currency_code,
        )
        for item in suggestions
    ]
    source_changed = any(item.side == "source" for item in suggestions)
    link = year_rates_link(asked, money=asked.source_currency) if source_changed else None
    if link:
        link["label"] = _("What if you mean %(amount)s %(chosen)s?") % {
            "amount": amount_text,
            "chosen": asked.source_currency,
        }
    return {"lines": lines, "link": link}
