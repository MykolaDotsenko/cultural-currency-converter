"""Conversions for a day when people paid with other money.

A person who picks Germany and 1985 means the money of Germany in 1985. The converter answers in
marks at once and says so (ADR-048). Where no rate of that day exists, the average of the year and
the time machine are the way on.
"""

from __future__ import annotations

from collections.abc import Sequence

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.countries.models import Currency
from apps.culture.rate_history import RATE_COUNTRIES, rate_years
from apps.culture.rates_through_time import VIEW_PLACES, RateQuestion
from apps.culture.rates_through_time_presentation import rates_url
from apps.culture.time_machine_presentation import country_year_link
from apps.exchange.application import (
    ConverterSubmissionCommand,
    HistoricalSuggestion,
    historical_currency_metadata,
)
from apps.exchange.old_rates import rate_expected, rates_since


def rates_since_text(source: Currency | None, destination: Currency | None) -> str:
    """How far back a pair goes, in one line."""

    if source is None or destination is None or source == destination:
        return ""
    since = rates_since(
        historical_currency_metadata(source), historical_currency_metadata(destination)
    )
    if since is None:
        return ""
    return _("%(source)s and %(destination)s: rates since %(day)s.") % {
        "source": source.code,
        "destination": destination.code,
        "day": date_format(since, "SHORT_DATE_FORMAT"),
    }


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


def old_money_notes(
    asked: ConverterSubmissionCommand,
    suggestions: Sequence[HistoricalSuggestion],
    *,
    amount_text: str,
) -> dict[str, object]:
    """Says in one or two sentences which money the answer is in, and why not the chosen one."""

    lines, source_changed = [], False
    for item in suggestions:
        money = item.suggestion
        words = {
            "country": local_name(money.country_name),
            "money": local_name(money.suggested_currency_name),
            "day": date_format(money.selected_date, "SHORT_DATE_FORMAT"),
            "amount": amount_text,
            "code": money.suggested_currency_code,
            "chosen": money.selected_currency_code,
        }
        if item.side == "source":
            source_changed = True
            text = _(
                "%(country)s, %(day)s. The money then was the %(money)s, so this is "
                "%(amount)s %(code)s, not %(amount)s %(chosen)s."
            )
        else:
            text = _(
                "%(country)s, %(day)s. The money then was the %(money)s, so the answer is in "
                "%(code)s."
            )
        lines.append(text % words)
    link = year_rates_link(asked, money=asked.source_currency) if source_changed else None
    if link:
        link["label"] = _("What if you mean %(amount)s %(chosen)s?") % {
            "amount": amount_text,
            "chosen": asked.source_currency,
        }
    return {"lines": lines, "link": link}
