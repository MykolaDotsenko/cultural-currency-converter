"""The last rates that were read, kept in the database (ADR-047).

The cache forgets when the server sleeps or a release starts. These rows do not, so a person still
gets a dated rate while the rate service is down. Nothing here ever fails a page: a database that
cannot be read or written only means that there is no older rate.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from decimal import Context, Decimal

from django.core.cache import cache
from django.db import transaction

from apps.countries.models import Currency
from apps.exchange.cache import deserialize_quote, serialize_quote
from apps.exchange.domain import (
    DEFAULT_SOURCE_POLICY,
    FxDomainError,
    FxSourcePolicy,
    ObservationGranularity,
    RateQuote,
)
from apps.exchange.models import LastRate
from apps.exchange.providers.base import FxProvider, FxProviderError, FxProviderUnsupportedPair

logger = logging.getLogger("cultural_currency.exchange")

# One table against the euro gives a rate between any two of its currencies.
TABLE_BASE = "EUR"
TABLE_GOOD_FOR = timedelta(hours=24)
_TRIED_KEY = "fx:last-rates:table-tried"
_TRY_AGAIN_SECONDS = 60 * 60
# Small rates keep their figures too: a rupiah is a very small part of a euro.
_FIGURES = Context(prec=12)


def _policy_key(policy: FxSourcePolicy) -> str:
    return f"{policy.mode.value}:{policy.cache_identity}"


def _warn(operation: str) -> None:
    logger.warning(
        "fx_last_rate_store_failed",
        extra={"dependency": "database", "operation": operation, "outcome": "failure"},
        exc_info=True,
    )


class LastRateStore:
    def find(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy
    ) -> dict[str, RateQuote]:
        """The rates kept for these pairs, whatever their age. The gateway judges the age."""

        try:
            # A savepoint: a failed query must not spoil the transaction of the caller.
            with transaction.atomic():
                rows = list(
                    LastRate.objects.filter(
                        base=base.upper(),
                        quote__in=[code.upper() for code in quotes],
                        policy=_policy_key(policy),
                    )
                )
        except Exception:
            _warn("find")
            return {}
        found = {row.quote: deserialize_quote(row.payload) for row in rows}
        return {code: quote for code, quote in found.items() if quote is not None}

    def through_euro(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy
    ) -> dict[str, RateQuote]:
        """Rates worked out from the table against the euro, for pairs nobody has asked for."""

        base = base.upper()
        codes = {code.upper() for code in quotes} - {base}
        if policy != DEFAULT_SOURCE_POLICY or base == TABLE_BASE or not codes:
            return {}
        table = self.find(TABLE_BASE, [base, *codes], policy)
        home = table.get(base)
        if home is None:
            return {}
        found = {}
        for code in codes:
            legs: tuple[RateQuote, ...]
            if code == TABLE_BASE:
                rate, legs = _FIGURES.divide(Decimal(1), home.rate), (home,)
            elif code in table:
                rate = _FIGURES.divide(table[code].rate, home.rate)
                legs = (home, table[code])
            else:
                continue
            try:
                found[code] = _joined(base, code, rate, legs)
            except FxDomainError:
                continue
        return found

    def keep(self, quotes: Iterable[RateQuote]) -> None:
        rows = [
            LastRate(
                base=quote.base_currency,
                quote=quote.quote_currency,
                policy=_policy_key(quote.provider_policy),
                payload=serialize_quote(quote),
                fetched_at=quote.fetched_at,
            )
            for quote in quotes
        ]
        if not rows:
            return
        try:
            with transaction.atomic():
                LastRate.objects.bulk_create(
                    rows,
                    update_conflicts=True,
                    unique_fields=["base", "quote", "policy"],
                    update_fields=["payload", "fetched_at"],
                )
        except Exception:
            _warn("keep")

    def refresh_table(self, provider: FxProvider, *, now: datetime) -> None:
        """Read the whole table at most once a day, right after the service has answered."""

        try:
            if not cache.add(_TRIED_KEY, 1, _TRY_AGAIN_SECONDS):
                return
        except Exception:
            _warn("refresh_table")
            return
        self.fill_table(provider, now=now, good_for=TABLE_GOOD_FOR)

    def fill_table(self, provider: FxProvider, *, now: datetime, good_for: timedelta) -> int:
        """Read the table if a row is missing or older than ``good_for``. Says how many it read."""

        try:
            with transaction.atomic():
                active = Currency.objects.filter(is_active=True)
                codes = set(active.values_list("code", flat=True)) - {TABLE_BASE}
                with_guide = codes & set(active.with_guide().values_list("code", flat=True))
                recent = set(
                    LastRate.objects.filter(
                        base=TABLE_BASE,
                        policy=_policy_key(DEFAULT_SOURCE_POLICY),
                        fetched_at__gt=now - good_for,
                    ).values_list("quote", flat=True)
                )
        except Exception:
            _warn("fill_table")
            return 0
        if not codes - recent:
            return 0
        # The service refuses the whole question when it no longer knows one of the currencies. Then
        # the money of the countries with a guide is asked for alone.
        for asked in (codes, with_guide):
            try:
                table = provider.latest_quotes(TABLE_BASE, sorted(asked), DEFAULT_SOURCE_POLICY)
            except FxProviderUnsupportedPair:
                continue
            except FxProviderError:
                # The provider has already logged why. People still get the rate of their own pair.
                return 0
            self.keep(table.values())
            return len(table)
        return 0


def _joined(base: str, quote: str, rate: Decimal, legs: tuple[RateQuote, ...]) -> RateQuote:
    granularities = {leg.observation_granularity for leg in legs}
    return RateQuote(
        base_currency=base,
        quote_currency=quote,
        rate=rate,
        requested_date=None,
        # Two days joined are only as new as the older one.
        effective_date=min(leg.effective_date for leg in legs),
        fetched_at=min(leg.fetched_at for leg in legs),
        provider_policy=DEFAULT_SOURCE_POLICY,
        provider_keys=tuple(sorted({key for leg in legs for key in leg.provider_keys})),
        historical=False,
        observation_granularity=(
            granularities.pop() if len(granularities) == 1 else ObservationGranularity.UNKNOWN
        ),
    )
