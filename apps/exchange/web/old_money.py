"""The way out when a conversion for an old day has no rate: old money, or the time machine."""

from __future__ import annotations

from collections.abc import Sequence

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.countries.models import Currency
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
    """What people paid with that day, one button that uses it, and the same year in prices.

    The button appears only when a rate is expected for that money. The number stays and the
    money changes, so the button names both: nobody should take 100 markkaa for 100 euros.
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
        "year_link": country_year_link(command.source_country, day.year)
        or country_year_link(command.destination_country, day.year),
    }
