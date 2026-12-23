"""Latest reference rates from one home currency, shared by pages that price cities."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from apps.countries.models import Currency
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.domain import ConversionRepresentationError, RateQuote
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion

logger = logging.getLogger("cultural_currency.exchange")


@dataclass(frozen=True, slots=True)
class CityRates:
    units_per_home: dict[str, Decimal]
    quotes: tuple[RateQuote, ...]
    stale: bool


def rates_from_home(
    home: Currency, others: Iterable[Currency], *, gateway: LatestQuoteGateway
) -> CityRates:
    """A currency whose rate cannot be read is left out; the page then shows local money only."""

    units, quotes, stale = {home.code: Decimal(1)}, [], False
    for currency in others:
        if currency.code in units:
            continue
        try:
            result = quote_conversion(
                amount=Decimal(1),
                base_currency=home.code,
                quote_currency=currency.code,
                quote_minor_units=currency.minor_units,
                gateway=gateway,
            )
        except (FxProviderError, ConversionRepresentationError) as exc:
            logger.warning("city_rate_unavailable", extra={"error_code": exc.__class__.__name__})
            continue
        units[currency.code] = result.quote.rate
        quotes.append(result.quote)
        stale = stale or result.stale
    return CityRates(units_per_home=units, quotes=tuple(quotes), stale=stale)
