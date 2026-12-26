from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from apps.exchange.domain import (
    FxSourcePolicy,
    ObservationGranularity,
    ProviderPolicyMode,
    RateQuote,
    RateSeries,
    RateSeriesGrouping,
    normalize_currency_code,
)
from apps.exchange.providers.base import FxProviderUnsupportedPair
from apps.exchange.providers.frankfurter import parse_series_payload

# Deterministic browser-quality fixture values expressed as units per EUR.
# This provider is enabled only through FX_TEST_FIXTURE_ENABLED in APP_ENV=test.
_REFERENCE_PER_EUR = {
    "EUR": Decimal("1"),
    "JPY": Decimal("174.5"),
    "NOK": Decimal("11.8"),
    "USD": Decimal("1.08"),
    "AED": Decimal("3.97"),
    "AUD": Decimal("1.65"),
    "BRL": Decimal("6.05"),
    "CAD": Decimal("1.54"),
    "CHF": Decimal("0.93"),
    "CNY": Decimal("7.2"),
    "CZK": Decimal("24.5"),
    "DKK": Decimal("7.46"),
    "GBP": Decimal("0.84"),
    "IDR": Decimal("19700"),
    "INR": Decimal("99"),
    "KRW": Decimal("1430"),
    "MXN": Decimal("21.4"),
    "NZD": Decimal("1.99"),
    "PLN": Decimal("4.4"),
    "SEK": Decimal("11.2"),
    "SGD": Decimal("1.39"),
    "THB": Decimal("36.4"),
    "TRY": Decimal("55"),
    "UAH": Decimal("48.2"),
    "ZAR": Decimal("19"),
    # Money without a country of ours: a usual one, a tiny one, one with three decimals.
    "HUF": Decimal("390"),
    "IRR": Decimal("2150000"),
    "KWD": Decimal("0.332"),
    "FIM": Decimal("5.94573"),
    "FRF": Decimal("6.55957"),
    "DEM": Decimal("1.95583"),
    "ITL": Decimal("1936.27"),
    "ESP": Decimal("166.386"),
    "PTE": Decimal("200.482"),
    "NLG": Decimal("2.20371"),
}
_PROVIDER_KEY = "browser-quality-fixture"


def _provider_keys(policy: FxSourcePolicy) -> tuple[str, ...]:
    if policy.mode is ProviderPolicyMode.PINNED:
        return (policy.provider_key or _PROVIDER_KEY,)
    if policy.include_attribution:
        return (_PROVIDER_KEY,)
    return ()


def _rate(base: str, quote: str) -> Decimal:
    base_code = normalize_currency_code(base)
    quote_code = normalize_currency_code(quote)
    try:
        base_per_eur = _REFERENCE_PER_EUR[base_code]
        quote_per_eur = _REFERENCE_PER_EUR[quote_code]
    except KeyError as exc:
        raise FxProviderUnsupportedPair(
            f"Deterministic test FX fixture does not support {base_code}/{quote_code}."
        ) from exc
    return quote_per_eur / base_per_eur


class DeterministicTestFxProvider:
    """Offline FX provider for browser/release-quality tests only."""

    def latest_quote(
        self,
        base: str,
        quote: str,
        policy: FxSourcePolicy,
    ) -> RateQuote:
        fetched_at = datetime.now(UTC)
        return RateQuote(
            base_currency=base,
            quote_currency=quote,
            rate=_rate(base, quote),
            requested_date=None,
            effective_date=fetched_at.date(),
            fetched_at=fetched_at,
            provider_policy=policy,
            provider_keys=_provider_keys(policy),
            historical=False,
            observation_granularity=ObservationGranularity.DAILY,
        )

    def latest_quotes(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy
    ) -> dict[str, RateQuote]:
        # As the real service: a currency without a rate is left out of the table.
        return {
            quote: self.latest_quote(base, quote, policy)
            for quote in quotes
            if quote in _REFERENCE_PER_EUR
        }

    def quotes_on(
        self, base: str, quotes: Sequence[str], day: date, policy: FxSourcePolicy
    ) -> dict[str, RateQuote]:
        return {
            quote: self.historical_quote(base, quote, day, policy)
            for quote in quotes
            if quote in _REFERENCE_PER_EUR
        }

    def historical_quote(
        self,
        base: str,
        quote: str,
        requested_date: date,
        policy: FxSourcePolicy,
    ) -> RateQuote:
        return RateQuote(
            base_currency=base,
            quote_currency=quote,
            rate=_rate(base, quote),
            requested_date=requested_date,
            effective_date=requested_date,
            fetched_at=datetime.now(UTC),
            provider_policy=policy,
            provider_keys=_provider_keys(policy),
            historical=True,
            observation_granularity=ObservationGranularity.DAILY,
        )

    def rate_series(
        self,
        base: str,
        quote: str,
        start_date: date,
        end_date: date,
        grouping: RateSeriesGrouping,
        policy: FxSourcePolicy,
    ) -> RateSeries:
        """The same rows the real service sends, read by the same code.

        A series starts with the rate in force before the range, a week or a month carries its
        first day, and one of them comes twice. An earlier version of this fixture did none of
        that, and hid a chart that never opened.
        """

        baseline = _rate(base, quote)
        if grouping is RateSeriesGrouping.MONTH:
            day = start_date.replace(day=1)
        elif grouping is RateSeriesGrouping.WEEK:
            day = start_date - timedelta(days=start_date.weekday())
        else:
            day = start_date - timedelta(days=1)
        rows: list[dict[str, object]] = []
        while day <= end_date:
            # Small deterministic movement exercises chart variation without
            # pretending this fixture is real market data.
            multiplier = Decimal("1") + Decimal(len(rows) % 9) / Decimal("1000")
            rows.append(
                {
                    "date": day.isoformat(),
                    "base": base,
                    "quote": quote,
                    "rate": baseline * multiplier,
                }
            )
            if grouping is RateSeriesGrouping.MONTH:
                day = (day + timedelta(days=31)).replace(day=1)
            else:
                day += timedelta(days=7 if grouping is RateSeriesGrouping.WEEK else 1)
        if grouping is not RateSeriesGrouping.DAILY:
            rows.append(rows[len(rows) // 2])
        return parse_series_payload(
            rows,
            expected_base=base,
            expected_quote=quote,
            start_date=start_date,
            end_date=end_date,
            grouping=grouping,
            policy=policy,
            fetched_at=datetime.now(UTC),
        )
