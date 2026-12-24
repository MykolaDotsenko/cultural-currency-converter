"""Latest reference rates from one home currency, shared by pages that price cities."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from apps.countries.models import Currency
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, RateQuote


@dataclass(frozen=True, slots=True)
class CityRates:
    units_per_home: dict[str, Decimal]
    quotes: tuple[RateQuote, ...]
    stale: bool


def rates_from_home(
    home: Currency, others: Iterable[Currency], *, gateway: LatestQuoteGateway
) -> CityRates:
    """A currency whose rate cannot be read is left out; the page then shows local money only."""

    codes = [code for code in dict.fromkeys(currency.code for currency in others)]
    wanted = [code for code in codes if code != home.code]
    found = (
        gateway.get_many(home.code, wanted, DEFAULT_SOURCE_POLICY, now=datetime.now(UTC))
        if wanted
        else {}
    )
    return CityRates(
        units_per_home={home.code: Decimal(1)} | {code: row[0].rate for code, row in found.items()},
        quotes=tuple(quote for quote, _ in found.values()),
        stale=any(stale for _, stale in found.values()),
    )
