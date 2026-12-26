from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

from django.utils.translation import gettext as _

from apps.exchange.cache import HistoricalQuoteGateway, HistoricalSeriesGateway, LatestQuoteGateway
from apps.exchange.domain import (
    DEFAULT_SOURCE_POLICY,
    ConversionRepresentationError,
    ConversionResult,
    FxDomainError,
    FxSourcePolicy,
    HistoricalCurrencyMetadata,
    HistoricalDateError,
    HistoricalObservationUnavailable,
    HistoricalOutOfCoverage,
    RateSeriesGrouping,
    RateSeriesRangeError,
    RateSeriesResult,
    ThenNowComparison,
    convert_amount,
    normalize_currency_code,
    same_currency_quote,
    validate_historical_currency_metadata,
)
from apps.exchange.old_rates import MONTHLY_POLICY, daily_policy, monthly_rate_possible
from apps.exchange.providers.base import FxProviderUnsupportedPair

logger = logging.getLogger("cultural_currency.exchange")


def quote_conversion(
    *,
    amount: Decimal,
    base_currency: str,
    quote_currency: str,
    quote_minor_units: int,
    gateway: LatestQuoteGateway,
    policy: FxSourcePolicy = DEFAULT_SOURCE_POLICY,
    now: datetime | None = None,
) -> ConversionResult:
    current_time = now or datetime.now(UTC)
    base_code = normalize_currency_code(base_currency)
    quote_code = normalize_currency_code(quote_currency)
    if base_code == quote_code:
        quote = same_currency_quote(base_code, fetched_at=current_time)
        return ConversionResult(
            input_amount=amount,
            output_amount=convert_amount(amount, quote, minor_units=quote_minor_units),
            quote=quote,
            stale=False,
        )

    quote, stale = gateway.get(base_code, quote_code, policy, now=current_time)
    return ConversionResult(
        input_amount=amount,
        output_amount=convert_amount(amount, quote, minor_units=quote_minor_units),
        quote=quote,
        stale=stale,
    )


def _quote_on_day(
    *,
    amount: Decimal,
    base_currency: str,
    quote_currency: str,
    quote_minor_units: int,
    requested_date: date,
    gateway: HistoricalQuoteGateway | Callable[[], HistoricalQuoteGateway],
    base_metadata: HistoricalCurrencyMetadata | None = None,
    quote_metadata: HistoricalCurrencyMetadata | None = None,
    policy: FxSourcePolicy,
    now: datetime | None = None,
    current_date: date | None = None,
) -> ConversionResult:
    current_time = now or datetime.now(UTC)
    validation_date = current_date or current_time.date()
    if requested_date > validation_date:
        raise HistoricalDateError(_("Historical date cannot be in the future."))

    if base_metadata is not None:
        validate_historical_currency_metadata(base_metadata, requested_date)
    if quote_metadata is not None:
        validate_historical_currency_metadata(quote_metadata, requested_date)

    base_code = normalize_currency_code(base_currency)
    quote_code = normalize_currency_code(quote_currency)
    if base_code == quote_code:
        quote = same_currency_quote(
            base_code,
            fetched_at=current_time,
            requested_date=requested_date,
        )
        return ConversionResult(
            input_amount=amount,
            output_amount=convert_amount(amount, quote, minor_units=quote_minor_units),
            quote=quote,
            stale=False,
        )

    resolved_gateway = gateway() if callable(gateway) else gateway
    quote = resolved_gateway.get(base_code, quote_code, requested_date, policy)
    return ConversionResult(
        input_amount=amount,
        output_amount=convert_amount(amount, quote, minor_units=quote_minor_units),
        quote=quote,
        stale=False,
    )


def quote_historical_conversion(
    *,
    amount: Decimal,
    base_currency: str,
    quote_currency: str,
    quote_minor_units: int,
    requested_date: date,
    gateway: HistoricalQuoteGateway | Callable[[], HistoricalQuoteGateway],
    base_metadata: HistoricalCurrencyMetadata | None = None,
    quote_metadata: HistoricalCurrencyMetadata | None = None,
    policy: FxSourcePolicy = DEFAULT_SOURCE_POLICY,
    now: datetime | None = None,
    current_date: date | None = None,
) -> ConversionResult:
    """The rate of that day, or the month-end rate when daily ones do not go back so far."""

    def quote_with(chosen: FxSourcePolicy, *, daily: bool) -> ConversionResult:
        # The first day of the daily rates says nothing about the monthly ones.
        known = [
            metadata if daily or metadata is None else replace(metadata, coverage_from=None)
            for metadata in (base_metadata, quote_metadata)
        ]
        return _quote_on_day(
            amount=amount,
            base_currency=base_currency,
            quote_currency=quote_currency,
            quote_minor_units=quote_minor_units,
            requested_date=requested_date,
            gateway=gateway,
            base_metadata=known[0],
            quote_metadata=known[1],
            policy=chosen,
            now=now,
            current_date=current_date,
        )

    base_code = normalize_currency_code(base_currency)
    quote_code = normalize_currency_code(quote_currency)
    usual = policy
    if policy == DEFAULT_SOURCE_POLICY:
        usual = daily_policy(
            base_code, quote_code, requested_date, requested_date, otherwise=policy
        )
    try:
        return quote_with(usual, daily=True)
    except (HistoricalOutOfCoverage, HistoricalObservationUnavailable, FxProviderUnsupportedPair):
        if policy != DEFAULT_SOURCE_POLICY or not monthly_rate_possible(
            base_code, quote_code, requested_date
        ):
            raise
        try:
            return quote_with(MONTHLY_POLICY, daily=False)
        except (HistoricalObservationUnavailable, FxProviderUnsupportedPair):
            logger.info("No monthly rate stands behind the missing daily one")
        raise


MAX_RATE_SERIES_DAYS = 10 * 366
DAILY_SERIES_MAX_DAYS = 366
WEEKLY_SERIES_MAX_DAYS = 5 * 366


def select_rate_series_grouping(start_date: date, end_date: date) -> RateSeriesGrouping:
    if end_date < start_date:
        raise RateSeriesRangeError(_("The end date cannot be before the start date."))
    span_days = (end_date - start_date).days
    if span_days <= DAILY_SERIES_MAX_DAYS:
        return RateSeriesGrouping.DAILY
    if span_days <= WEEKLY_SERIES_MAX_DAYS:
        return RateSeriesGrouping.WEEK
    return RateSeriesGrouping.MONTH


def get_rate_series(
    *,
    base_currency: str,
    quote_currency: str,
    start_date: date,
    end_date: date,
    gateway: HistoricalSeriesGateway | Callable[[], HistoricalSeriesGateway],
    grouping: RateSeriesGrouping | None = None,
    policy: FxSourcePolicy = DEFAULT_SOURCE_POLICY,
    now: datetime | None = None,
    current_date: date | None = None,
) -> RateSeriesResult:
    current_time = now or datetime.now(UTC)
    validation_date = current_date or current_time.date()
    if end_date < start_date:
        raise RateSeriesRangeError(_("The end date cannot be before the start date."))
    if end_date > validation_date:
        raise RateSeriesRangeError(_("The end date cannot be in the future."))
    # Months are few, so their line may cover every year we have.
    by_month = grouping is RateSeriesGrouping.MONTH or policy == MONTHLY_POLICY
    if not by_month and (end_date - start_date).days > MAX_RATE_SERIES_DAYS:
        raise RateSeriesRangeError(
            _("The period cannot be longer than %(max_rate_series_days)s days.")
            % {"max_rate_series_days": MAX_RATE_SERIES_DAYS}
        )

    base_code = normalize_currency_code(base_currency)
    quote_code = normalize_currency_code(quote_currency)
    resolved_grouping = grouping or select_rate_series_grouping(start_date, end_date)
    if policy == DEFAULT_SOURCE_POLICY:
        policy = daily_policy(base_code, quote_code, start_date, end_date, otherwise=policy)
    resolved_gateway = gateway() if callable(gateway) else gateway
    series, stale = resolved_gateway.get(
        base_code,
        quote_code,
        start_date,
        end_date,
        resolved_grouping,
        policy,
        now=current_time,
    )
    return RateSeriesResult(series=series, stale=stale)


def compare_historical_to_latest(
    historical: ConversionResult,
    latest: ConversionResult,
) -> ThenNowComparison:
    if historical.quote.rate <= 0:
        raise FxDomainError("Historical comparison rate must be positive.")
    try:
        percent = (
            (latest.quote.rate - historical.quote.rate) / historical.quote.rate * Decimal("100")
        ).quantize(Decimal("0.1"), rounding=ROUND_HALF_EVEN)
    except InvalidOperation as exc:
        raise ConversionRepresentationError(
            "Then & now rate difference cannot be represented at display precision."
        ) from exc
    return ThenNowComparison(
        historical=historical,
        latest=latest,
        rate_difference_percent=percent,
    )
