"""How far back a rate can go, and the monthly rates behind the daily ones.

The daily mix of Frankfurter starts at a different day for each currency. For some of them the
Bank for International Settlements (BIS) has month-end rates years earlier, through the same
service. It restates old money in today's units, so a pair may use it only from the first month
end after today's unit began: a price in "Australian dollars" of 1965 would be a fiction.
"""

from __future__ import annotations

from datetime import date

from apps.exchange.domain import FxSourcePolicy, HistoricalCurrencyMetadata, ProviderPolicyMode

MONTHLY_POLICY = FxSourcePolicy(mode=ProviderPolicyMode.PINNED, provider_key="bis")

# The first month end that is both in the BIS series (read on 24 December 2026) and in the
# present unit. The baht, the Singapore and New Zealand dollars and the dirham are left out: we
# opened no source for the first day of their present unit. After a reform later than the daily
# rates (peso, real, lira, złoty, koruna) the monthly ones add nothing.
_MONTHLY_SINCE = {
    "AUD": date(1966, 2, 28),
    "CAD": date(1945, 1, 31),
    "CHF": date(1953, 9, 30),
    "CNY": date(1957, 1, 31),
    "DKK": date(1953, 9, 30),
    "GBP": date(1953, 8, 31),
    "IDR": date(1967, 1, 31),
    "INR": date(1957, 1, 31),
    "JPY": date(1957, 1, 31),
    "KRW": date(1962, 6, 30),
    "NOK": date(1953, 12, 31),
    "SEK": date(1953, 9, 30),
    "USD": date(1945, 1, 31),
    "ZAR": date(1961, 2, 28),
}


# One of the sources gives the escudo of 1986 as 0.41 per US dollar instead of 150, so the mix of
# that year is half of the true rate. The Bundesbank series has it right (read on 25 December
# 2026, and close to the yearly average of the time machine).
_ESCUDO_POLICY = FxSourcePolicy(mode=ProviderPolicyMode.PINNED, provider_key="bbk")
_ESCUDO_WRONG = (date(1986, 1, 1), date(1986, 12, 31))


def daily_policy(
    base: str, quote: str, start: date, end: date, *, otherwise: FxSourcePolicy
) -> FxSourcePolicy:
    """The usual mix of sources, except where we know that it is wrong."""

    first, last = _ESCUDO_WRONG
    if "PTE" in (base, quote) and start <= last and end >= first:
        return _ESCUDO_POLICY
    return otherwise


def monthly_rate_since(base: str, quote: str) -> date | None:
    """The first month end both kinds of money have a monthly rate for."""

    first, second = _MONTHLY_SINCE.get(base), _MONTHLY_SINCE.get(quote)
    return max(first, second) if first and second else None


def monthly_rate_possible(base: str, quote: str, day: date) -> bool:
    since = monthly_rate_since(base, quote)
    return since is not None and day >= since


def _daily_since(currency: HistoricalCurrencyMetadata) -> date | None:
    if currency.coverage_from is None:
        return None
    return max(currency.coverage_from, currency.active_from or currency.coverage_from)


def rates_since(base: HistoricalCurrencyMetadata, quote: HistoricalCurrencyMetadata) -> date | None:
    """The first day we can convert this pair for, or None when we do not know it."""

    first, second = _daily_since(base), _daily_since(quote)
    if first is None or second is None:
        return None
    daily = max(first, second)
    monthly = monthly_rate_since(base.code, quote.code)
    return min(daily, monthly) if monthly else daily


def rate_expected(
    base: HistoricalCurrencyMetadata, quote: HistoricalCurrencyMetadata, day: date
) -> bool:
    """Whether a conversion on ``day`` is worth offering."""

    since = rates_since(base, quote)
    return (
        since is not None
        and since <= day
        and all(money.active_to is None or day <= money.active_to for money in (base, quote))
    )
