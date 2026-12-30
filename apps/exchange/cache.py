from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol

from django.core.cache import cache

from apps.exchange.domain import (
    FxSourcePolicy,
    HistoricalObservationUnavailable,
    ObservationGranularity,
    ProviderPolicyMode,
    RateQuote,
    RateSeries,
    RateSeriesGrouping,
    RateSeriesPoint,
    normalize_currency_code,
)
from apps.exchange.providers.base import (
    FxProvider,
    FxProviderError,
    FxProviderInvalidPayload,
    FxProviderUnavailable,
)

logger = logging.getLogger("cultural_currency.exchange")
CACHE_VERSION = "v1"
# After a failed read the next pages answer with the last rate at once instead of waiting again.
SERVICE_DOWN_KEY = "fx:service-down"
SERVICE_DOWN_SECONDS = 60


class QuoteFreshness(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    TOO_OLD = "too_old"


def _allowed_observation_gap(
    granularity: ObservationGranularity,
    *,
    daily_gap: timedelta,
) -> timedelta:
    return {
        ObservationGranularity.DAILY: daily_gap,
        ObservationGranularity.MONTHLY: timedelta(days=31),
        ObservationGranularity.QUARTERLY: timedelta(days=92),
        ObservationGranularity.UNKNOWN: daily_gap,
    }[granularity]


def latest_cache_key(base: str, quote: str, policy: FxSourcePolicy) -> str:
    base_code = normalize_currency_code(base)
    quote_code = normalize_currency_code(quote)
    return (
        f"fx:{CACHE_VERSION}:latest:{policy.mode.value}:{policy.cache_identity}:"
        f"{base_code}:{quote_code}"
    )


def historical_cache_key(
    base: str,
    quote: str,
    effective_date: date,
    policy: FxSourcePolicy,
) -> str:
    base_code = normalize_currency_code(base)
    quote_code = normalize_currency_code(quote)
    return (
        f"fx:{CACHE_VERSION}:historical:{policy.mode.value}:{policy.cache_identity}:"
        f"{base_code}:{quote_code}:{effective_date.isoformat()}"
    )


def rate_series_cache_key(
    base: str,
    quote: str,
    start_date: date,
    end_date: date,
    grouping: RateSeriesGrouping,
    policy: FxSourcePolicy,
) -> str:
    base_code = normalize_currency_code(base)
    quote_code = normalize_currency_code(quote)
    return (
        f"fx-series:{CACHE_VERSION}:{policy.mode.value}:{policy.cache_identity}:"
        f"{base_code}:{quote_code}:{start_date.isoformat()}:{end_date.isoformat()}:"
        f"{grouping.value}"
    )


def historical_resolution_cache_key(
    base: str,
    quote: str,
    requested_date: date,
    policy: FxSourcePolicy,
) -> str:
    base_code = normalize_currency_code(base)
    quote_code = normalize_currency_code(quote)
    return (
        f"fx:{CACHE_VERSION}:historical-resolution:{policy.mode.value}:{policy.cache_identity}:"
        f"{base_code}:{quote_code}:{requested_date.isoformat()}"
    )


def serialize_quote(quote: RateQuote) -> dict[str, Any]:
    return {
        "base_currency": quote.base_currency,
        "quote_currency": quote.quote_currency,
        "rate": str(quote.rate),
        "requested_date": quote.requested_date.isoformat() if quote.requested_date else None,
        "effective_date": quote.effective_date.isoformat(),
        "fetched_at": quote.fetched_at.isoformat(),
        "provider_policy": {
            "mode": quote.provider_policy.mode.value,
            "provider_key": quote.provider_policy.provider_key,
            "include_attribution": quote.provider_policy.include_attribution,
        },
        "provider_keys": list(quote.provider_keys),
        "historical": quote.historical,
        "observation_granularity": quote.observation_granularity.value,
    }


def deserialize_quote(value: Any) -> RateQuote | None:
    if not isinstance(value, dict):
        return None
    try:
        raw_policy = value["provider_policy"]
        raw_provider_keys = value["provider_keys"]
        raw_historical = value["historical"]
        if not isinstance(raw_policy, dict):
            return None
        if not isinstance(raw_provider_keys, (list, tuple)) or not all(
            isinstance(key, str) for key in raw_provider_keys
        ):
            return None
        if not isinstance(raw_historical, bool):
            return None
        policy = FxSourcePolicy(
            mode=ProviderPolicyMode(raw_policy["mode"]),
            provider_key=raw_policy.get("provider_key"),
            include_attribution=bool(raw_policy.get("include_attribution", True)),
        )
        return RateQuote(
            base_currency=value["base_currency"],
            quote_currency=value["quote_currency"],
            rate=Decimal(value["rate"]),
            requested_date=(
                date.fromisoformat(value["requested_date"]) if value.get("requested_date") else None
            ),
            effective_date=date.fromisoformat(value["effective_date"]),
            fetched_at=datetime.fromisoformat(value["fetched_at"]),
            provider_policy=policy,
            provider_keys=tuple(raw_provider_keys),
            historical=raw_historical,
            observation_granularity=ObservationGranularity(value["observation_granularity"]),
        )
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None


def serialize_series(series: RateSeries) -> dict[str, Any]:
    return {
        "base_currency": series.base_currency,
        "quote_currency": series.quote_currency,
        "start_date": series.start_date.isoformat(),
        "end_date": series.end_date.isoformat(),
        "grouping": series.grouping.value,
        "fetched_at": series.fetched_at.isoformat(),
        "provider_policy": {
            "mode": series.provider_policy.mode.value,
            "provider_key": series.provider_policy.provider_key,
            "include_attribution": series.provider_policy.include_attribution,
        },
        "observation_granularity": series.observation_granularity.value,
        "points": [
            {
                "observation_date": point.observation_date.isoformat(),
                "rate": str(point.rate),
                "provider_keys": list(point.provider_keys),
            }
            for point in series.points
        ],
    }


def deserialize_series(value: Any) -> RateSeries | None:
    if not isinstance(value, dict):
        return None
    try:
        raw_policy = value["provider_policy"]
        raw_points = value["points"]
        if not isinstance(raw_policy, dict) or not isinstance(raw_points, list):
            return None
        policy = FxSourcePolicy(
            mode=ProviderPolicyMode(raw_policy["mode"]),
            provider_key=raw_policy.get("provider_key"),
            include_attribution=bool(raw_policy.get("include_attribution", True)),
        )
        points: list[RateSeriesPoint] = []
        for raw_point in raw_points:
            if not isinstance(raw_point, dict):
                return None
            raw_provider_keys = raw_point.get("provider_keys")
            if not isinstance(raw_provider_keys, (list, tuple)) or not all(
                isinstance(key, str) for key in raw_provider_keys
            ):
                return None
            points.append(
                RateSeriesPoint(
                    observation_date=date.fromisoformat(raw_point["observation_date"]),
                    rate=Decimal(raw_point["rate"]),
                    provider_keys=tuple(raw_provider_keys),
                )
            )
        return RateSeries(
            base_currency=value["base_currency"],
            quote_currency=value["quote_currency"],
            start_date=date.fromisoformat(value["start_date"]),
            end_date=date.fromisoformat(value["end_date"]),
            grouping=RateSeriesGrouping(value["grouping"]),
            points=tuple(points),
            fetched_at=datetime.fromisoformat(value["fetched_at"]),
            provider_policy=policy,
            observation_granularity=ObservationGranularity(
                value.get("observation_granularity", ObservationGranularity.DAILY.value)
            ),
        )
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None


def classify_quote_freshness(
    quote: RateQuote | RateSeries,
    *,
    now: datetime,
    fresh_for: timedelta,
    stale_for: timedelta,
) -> QuoteFreshness:
    age = now.astimezone(UTC) - quote.fetched_at.astimezone(UTC)
    if age <= fresh_for:
        return QuoteFreshness.FRESH
    if age <= stale_for:
        return QuoteFreshness.STALE
    return QuoteFreshness.TOO_OLD


class LastRates(Protocol):
    """Rates that outlive the cache. See `last_rates.LastRateStore`."""

    def find(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy
    ) -> dict[str, RateQuote]: ...

    def through_euro(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy
    ) -> dict[str, RateQuote]: ...

    def keep(self, quotes: Iterable[RateQuote]) -> None: ...

    def refresh_table(self, provider: FxProvider, *, now: datetime) -> None: ...


class LatestQuoteGateway:
    def __init__(
        self,
        provider: FxProvider,
        *,
        last_rates: LastRates | None = None,
        fresh_for: timedelta = timedelta(hours=6),
        stale_for: timedelta = timedelta(days=7),
        max_observation_gap: timedelta = timedelta(days=7),
        max_future_skew: timedelta = timedelta(minutes=5),
        physical_ttl_seconds: int = 8 * 24 * 60 * 60,
    ):
        if fresh_for <= timedelta(0) or stale_for <= fresh_for:
            raise ValueError("FX freshness windows must be positive and ordered.")
        if max_observation_gap < timedelta(0):
            raise ValueError("Latest FX observation gap cannot be negative.")
        if max_future_skew < timedelta(0):
            raise ValueError("Latest FX future clock skew cannot be negative.")
        self.provider = provider
        self.last_rates = last_rates
        self.fresh_for = fresh_for
        self.stale_for = stale_for
        self.max_observation_gap = max_observation_gap
        self.max_future_skew = max_future_skew
        self.physical_ttl_seconds = physical_ttl_seconds

    def get(
        self, base: str, quote: str, policy: FxSourcePolicy, *, now: datetime
    ) -> tuple[RateQuote, bool]:
        key = latest_cache_key(base, quote, policy)
        cached = self._valid_cached(base, quote, policy, now=now)

        if (
            cached
            and classify_quote_freshness(
                cached, now=now, fresh_for=self.fresh_for, stale_for=self.stale_for
            )
            is QuoteFreshness.FRESH
        ):
            return cached, False

        if self._service_is_down() and (
            last := self._last_known(cached, base, quote, policy, now=now)
        ):
            return last, True

        try:
            fresh = self.provider.latest_quote(base, quote, policy)
            self._assert_quote_identity(
                fresh,
                base=base,
                quote=quote,
                policy=policy,
                now=now,
            )
        except (FxProviderUnavailable, FxProviderInvalidPayload) as error:
            self._remember_failure(error)
            last = self._last_known(cached, base, quote, policy, now=now)
            if last is not None:
                logger.warning(
                    "fx_stale_fallback",
                    extra={
                        "dependency": "cache",
                        "operation": "latest_quote",
                        "outcome": "degraded",
                        "cache_status": "stale_fallback",
                        "stale": True,
                    },
                )
                return last, True
            raise

        self._cache_set(key, fresh)
        if self.last_rates is not None:
            self.last_rates.keep([fresh])
            self.last_rates.refresh_table(self.provider, now=now)
        return fresh, False

    def get_many(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy, *, now: datetime
    ) -> dict[str, tuple[RateQuote, bool]]:
        """The newest rates of many currencies with one request for all that are not fresh here.

        A currency without a usable rate is missing from the answer. The same cache entries serve
        a single pair, so a page of many cities and the converter show the same rate.
        """

        found: dict[str, tuple[RateQuote, bool]] = {}
        stale: dict[str, RateQuote] = {}
        known = self._many_valid(base, list(dict.fromkeys(quotes)), policy, now=now)
        for code, cached in known.items():
            match classify_quote_freshness(
                cached, now=now, fresh_for=self.fresh_for, stale_for=self.stale_for
            ):
                case QuoteFreshness.FRESH:
                    found[code] = (cached, False)
                case QuoteFreshness.STALE:
                    stale[code] = cached

        missing = [code for code in dict.fromkeys(quotes) if code not in found]
        if not missing:
            return found
        lost = [code for code in missing if code not in stale]
        if self._service_is_down():
            stale |= self._through_euro(base, lost, policy, now=now)
            if len(stale) == len(missing):
                return found | {code: (quote, True) for code, quote in stale.items()}
        try:
            fresh = self.provider.latest_quotes(base, missing, policy)
        except FxProviderError as exc:
            logger.warning(
                "fx_many_unavailable",
                extra={
                    "dependency": "fx",
                    "operation": "latest_quotes",
                    "outcome": "degraded",
                    "error_code": exc.__class__.__name__,
                },
            )
            fresh = {}
            self._remember_failure(exc)
            stale |= self._through_euro(base, lost, policy, now=now)
        read = []
        for code in missing:
            quote = fresh.get(code)
            if quote is not None:
                try:
                    self._assert_quote_identity(
                        quote, base=base, quote=code, policy=policy, now=now
                    )
                except FxProviderInvalidPayload:
                    quote = None
            if quote is not None:
                self._cache_set(latest_cache_key(base, code, policy), quote)
                read.append(quote)
                found[code] = (quote, False)
            elif code in stale:
                found[code] = (stale[code], True)
        if self.last_rates is not None and read:
            self.last_rates.keep(read)
            self.last_rates.refresh_table(self.provider, now=now)
        return found

    def stored(
        self, base: str, quote: str, policy: FxSourcePolicy, *, now: datetime
    ) -> RateQuote | None:
        """The last rate already kept here, or None. It never asks the provider."""

        cached = self._valid_cached(base, quote, policy, now=now)
        return self._last_known(cached, base, quote, policy, now=now)

    def stored_many(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy, *, now: datetime
    ) -> dict[str, RateQuote]:
        """`stored` for many currencies. One without a usable rate is missing from the answer."""

        found = {
            code: quote
            for code, quote in self._many_valid(base, quotes, policy, now=now).items()
            if self._usable(quote, now=now)
        }
        lost = [code for code in quotes if code not in found]
        return found | self._through_euro(base, lost, policy, now=now)

    def _last_known(
        self,
        cached: RateQuote | None,
        base: str,
        quote: str,
        policy: FxSourcePolicy,
        *,
        now: datetime,
    ) -> RateQuote | None:
        """The kept rate of this pair, or else one worked out from the table against the euro."""

        return self._usable(cached, now=now) or self._through_euro(
            base, [quote], policy, now=now
        ).get(quote.upper())

    def _service_is_down(self) -> bool:
        try:
            return bool(cache.get(SERVICE_DOWN_KEY))
        except Exception:
            return False

    def _remember_failure(self, error: FxProviderError) -> None:
        """Only a silent service counts. One bad answer about one pair says nothing of others."""

        if not isinstance(error, FxProviderUnavailable):
            return
        try:
            cache.set(SERVICE_DOWN_KEY, 1, SERVICE_DOWN_SECONDS)
        except Exception:
            logger.debug("fx_service_state_not_kept", exc_info=True)

    def _usable(self, quote: RateQuote | None, *, now: datetime) -> RateQuote | None:
        """The rate, unless it is too old to be shown at all."""

        if quote is None:
            return None
        freshness = classify_quote_freshness(
            quote, now=now, fresh_for=self.fresh_for, stale_for=self.stale_for
        )
        return None if freshness is QuoteFreshness.TOO_OLD else quote

    def _through_euro(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy, *, now: datetime
    ) -> dict[str, RateQuote]:
        if self.last_rates is None or not quotes:
            return {}
        found = self.last_rates.through_euro(base, quotes, policy)
        return {code: quote for code, quote in found.items() if self._usable(quote, now=now)}

    def _valid_cached(
        self, base: str, quote: str, policy: FxSourcePolicy, *, now: datetime
    ) -> RateQuote | None:
        return self._many_valid(base, [quote], policy, now=now).get(quote)

    def _many_valid(
        self, base: str, quotes: Sequence[str], policy: FxSourcePolicy, *, now: datetime
    ) -> dict[str, RateQuote]:
        """What the cache holds and, for the rest, what the database holds."""

        found = {}
        for code in quotes:
            cached = self._cache_get(latest_cache_key(base, code, policy))
            if checked := self._checked(cached, base, code, policy, now=now):
                found[code] = checked
        missing = [code for code in quotes if code not in found]
        if missing and self.last_rates is not None:
            kept = self.last_rates.find(base, missing, policy)
            for code in missing:
                if checked := self._checked(kept.get(code.upper()), base, code, policy, now=now):
                    found[code] = checked
        return found

    def _checked(
        self,
        cached: RateQuote | None,
        base: str,
        quote: str,
        policy: FxSourcePolicy,
        *,
        now: datetime,
    ) -> RateQuote | None:
        if cached is None:
            return None
        try:
            self._assert_quote_identity(cached, base=base, quote=quote, policy=policy, now=now)
        except FxProviderInvalidPayload:
            logger.warning(
                "Ignoring semantically mismatched latest FX cache entry",
                extra={
                    "dependency": "cache",
                    "operation": "latest_quote",
                    "cache_operation": "get",
                    "outcome": "invalid_cache",
                    "cache_status": "invalid",
                },
            )
            return None
        return cached

    def _assert_quote_identity(
        self,
        quote_value: RateQuote,
        *,
        base: str,
        quote: str,
        policy: FxSourcePolicy,
        now: datetime,
    ) -> None:
        if quote_value.fetched_at.astimezone(UTC) > now.astimezone(UTC) + self.max_future_skew:
            raise FxProviderInvalidPayload(
                "Latest quote fetch timestamp exceeds the allowed future clock skew."
            )
        if quote_value.base_currency != base.upper() or quote_value.quote_currency != quote.upper():
            raise FxProviderInvalidPayload("Provider returned a quote for a different pair.")
        if quote_value.provider_policy != policy:
            raise FxProviderInvalidPayload(
                "Provider returned a quote under a different source policy."
            )
        if quote_value.historical or quote_value.requested_date is not None:
            raise FxProviderInvalidPayload("Latest quote gateway received historical semantics.")

        observation_gap = quote_value.fetched_at.astimezone(UTC).date() - quote_value.effective_date
        allowed_gap = _allowed_observation_gap(
            quote_value.observation_granularity,
            daily_gap=self.max_observation_gap,
        )
        if observation_gap > allowed_gap:
            raise FxProviderInvalidPayload(
                "Latest quote observation falls outside the allowed "
                f"{quote_value.observation_granularity.value} observation window."
            )

    def _cache_get(self, key: str) -> RateQuote | None:
        try:
            return deserialize_quote(cache.get(key))
        except Exception:
            logger.warning(
                "FX cache read failed",
                extra={
                    "dependency": "cache",
                    "operation": "latest_quote",
                    "cache_operation": "get",
                    "outcome": "failure",
                },
                exc_info=True,
            )
            return None

    def _cache_set(self, key: str, quote: RateQuote) -> None:
        try:
            cache.set(key, serialize_quote(quote), timeout=self.physical_ttl_seconds)
        except Exception:
            logger.warning(
                "FX cache write failed",
                extra={
                    "dependency": "cache",
                    "operation": "latest_quote",
                    "cache_operation": "set",
                    "outcome": "failure",
                },
                exc_info=True,
            )


class HistoricalSeriesGateway:
    def __init__(
        self,
        provider: FxProvider,
        *,
        fresh_for: timedelta = timedelta(hours=24),
        stale_for: timedelta = timedelta(days=30),
        max_future_skew: timedelta = timedelta(minutes=5),
        physical_ttl_seconds: int = 31 * 24 * 60 * 60,
    ):
        if fresh_for <= timedelta(0) or stale_for <= fresh_for:
            raise ValueError("FX series freshness windows must be positive and ordered.")
        if max_future_skew < timedelta(0):
            raise ValueError("FX series future clock skew cannot be negative.")
        self.provider = provider
        self.fresh_for = fresh_for
        self.stale_for = stale_for
        self.max_future_skew = max_future_skew
        self.physical_ttl_seconds = physical_ttl_seconds

    def get(
        self,
        base: str,
        quote: str,
        start_date: date,
        end_date: date,
        grouping: RateSeriesGrouping,
        policy: FxSourcePolicy,
        *,
        now: datetime,
    ) -> tuple[RateSeries, bool]:
        key = rate_series_cache_key(
            base,
            quote,
            start_date,
            end_date,
            grouping,
            policy,
        )
        cached = self._cache_get(key)
        if cached is not None:
            try:
                self._assert_series_identity(
                    cached,
                    base=base,
                    quote=quote,
                    start_date=start_date,
                    end_date=end_date,
                    grouping=grouping,
                    policy=policy,
                    now=now,
                )
            except FxProviderInvalidPayload:
                logger.warning(
                    "Ignoring semantically mismatched historical FX series cache entry",
                    extra={
                        "dependency": "cache",
                        "operation": "rate_series",
                        "cache_operation": "get",
                        "outcome": "invalid_cache",
                        "cache_status": "invalid",
                    },
                )
                cached = None

        if (
            cached is not None
            and classify_quote_freshness(
                cached,
                now=now,
                fresh_for=self.fresh_for,
                stale_for=self.stale_for,
            )
            is QuoteFreshness.FRESH
        ):
            return cached, False

        try:
            fresh = self.provider.rate_series(
                base,
                quote,
                start_date,
                end_date,
                grouping,
                policy,
            )
            self._assert_series_identity(
                fresh,
                base=base,
                quote=quote,
                start_date=start_date,
                end_date=end_date,
                grouping=grouping,
                policy=policy,
                now=now,
            )
        except (FxProviderUnavailable, FxProviderInvalidPayload):
            if (
                cached is not None
                and classify_quote_freshness(
                    cached,
                    now=now,
                    fresh_for=self.fresh_for,
                    stale_for=self.stale_for,
                )
                is QuoteFreshness.STALE
            ):
                logger.warning(
                    "fx_stale_fallback",
                    extra={
                        "dependency": "cache",
                        "operation": "rate_series",
                        "outcome": "degraded",
                        "cache_status": "stale_fallback",
                        "stale": True,
                    },
                )
                return cached, True
            raise

        self._cache_set(key, fresh)
        return fresh, False

    def _assert_series_identity(
        self,
        series: RateSeries,
        *,
        base: str,
        quote: str,
        start_date: date,
        end_date: date,
        grouping: RateSeriesGrouping,
        policy: FxSourcePolicy,
        now: datetime,
    ) -> None:
        if series.fetched_at.astimezone(UTC) > now.astimezone(UTC) + self.max_future_skew:
            raise FxProviderInvalidPayload(
                "FX series fetch timestamp exceeds the allowed future clock skew."
            )
        if series.base_currency != base.upper() or series.quote_currency != quote.upper():
            raise FxProviderInvalidPayload("Provider returned a series for a different pair.")
        if series.start_date != start_date or series.end_date != end_date:
            raise FxProviderInvalidPayload("Provider returned a series for a different date range.")
        if series.grouping is not grouping:
            raise FxProviderInvalidPayload("Provider returned a series with different grouping.")
        if series.provider_policy != policy:
            raise FxProviderInvalidPayload(
                "Provider returned a series under a different source policy."
            )

    def _cache_get(self, key: str) -> RateSeries | None:
        try:
            return deserialize_series(cache.get(key))
        except Exception:
            logger.warning(
                "Historical FX series cache read failed",
                extra={
                    "dependency": "cache",
                    "operation": "rate_series",
                    "cache_operation": "get",
                    "outcome": "failure",
                },
                exc_info=True,
            )
            return None

    def _cache_set(self, key: str, series: RateSeries) -> None:
        try:
            cache.set(
                key,
                serialize_series(series),
                timeout=self.physical_ttl_seconds,
            )
        except Exception:
            logger.warning(
                "Historical FX series cache write failed",
                extra={
                    "dependency": "cache",
                    "operation": "rate_series",
                    "cache_operation": "set",
                    "outcome": "failure",
                },
                exc_info=True,
            )


class HistoricalQuoteGateway:
    def __init__(
        self,
        provider: FxProvider,
        *,
        max_previous_gap: timedelta = timedelta(days=7),
        physical_ttl_seconds: int = 365 * 24 * 60 * 60,
        recent_ttl_seconds: int = 60 * 60,
    ):
        if max_previous_gap < timedelta(0):
            raise ValueError("Historical previous-observation gap cannot be negative.")
        self.provider = provider
        self.max_previous_gap = max_previous_gap
        self.physical_ttl_seconds = physical_ttl_seconds
        self.recent_ttl_seconds = recent_ttl_seconds

    def get(
        self,
        base: str,
        quote: str,
        requested_date: date,
        policy: FxSourcePolicy,
    ) -> RateQuote:
        resolution_key = historical_resolution_cache_key(base, quote, requested_date, policy)
        cached = self._cache_get(resolution_key)
        if cached is not None:
            try:
                self._assert_quote_identity(
                    cached,
                    base=base,
                    quote=quote,
                    requested_date=requested_date,
                    policy=policy,
                )
                self._assert_gap(cached)
            except (FxProviderInvalidPayload, HistoricalObservationUnavailable):
                logger.warning(
                    "Ignoring semantically invalid historical FX resolution cache entry",
                    extra={
                        "dependency": "cache",
                        "operation": "historical_quote",
                        "cache_operation": "get",
                        "outcome": "invalid_cache",
                        "cache_status": "invalid",
                    },
                )
                cached = None
            else:
                return cached

        historical = self.provider.historical_quote(base, quote, requested_date, policy)
        self._assert_quote_identity(
            historical,
            base=base,
            quote=quote,
            requested_date=requested_date,
            policy=policy,
        )
        self._assert_gap(historical)

        self._cache_set(resolution_key, historical)
        self._cache_set(
            historical_cache_key(base, quote, historical.effective_date, policy),
            historical,
        )
        return historical

    def invalidate(
        self,
        base: str,
        quote: str,
        requested_date: date,
        policy: FxSourcePolicy,
    ) -> None:
        resolution_key = historical_resolution_cache_key(base, quote, requested_date, policy)
        cached = self._cache_get(resolution_key)
        keys = [resolution_key]
        if cached is not None:
            keys.append(historical_cache_key(base, quote, cached.effective_date, policy))
        for key in keys:
            try:
                cache.delete(key)
            except Exception:
                logger.warning(
                    "Historical FX cache invalidation failed",
                    extra={
                        "dependency": "cache",
                        "operation": "historical_quote",
                        "cache_operation": "delete",
                        "outcome": "failure",
                    },
                    exc_info=True,
                )

    def _assert_gap(self, quote: RateQuote) -> None:
        if quote.requested_date is None:
            raise FxProviderInvalidPayload("Historical quote omitted its requested date.")
        gap = quote.requested_date - quote.effective_date
        allowed_gap = _allowed_observation_gap(
            quote.observation_granularity,
            daily_gap=self.max_previous_gap,
        )
        if gap > allowed_gap:
            raise HistoricalObservationUnavailable(
                "No historical observation is available within the allowed "
                f"{quote.observation_granularity.value} observation window."
            )

    @staticmethod
    def _assert_quote_identity(
        quote_value: RateQuote,
        *,
        base: str,
        quote: str,
        requested_date: date,
        policy: FxSourcePolicy,
    ) -> None:
        if quote_value.base_currency != base.upper() or quote_value.quote_currency != quote.upper():
            raise FxProviderInvalidPayload("Provider returned a quote for a different pair.")
        if quote_value.provider_policy != policy:
            raise FxProviderInvalidPayload(
                "Provider returned a quote under a different source policy."
            )
        if not quote_value.historical or quote_value.requested_date != requested_date:
            raise FxProviderInvalidPayload(
                "Historical quote does not preserve the requested-date semantics."
            )

    def _cache_get(self, key: str) -> RateQuote | None:
        try:
            return deserialize_quote(cache.get(key))
        except Exception:
            logger.warning(
                "Historical FX cache read failed",
                extra={
                    "dependency": "cache",
                    "operation": "historical_quote",
                    "cache_operation": "get",
                    "outcome": "failure",
                },
                exc_info=True,
            )
            return None

    def _cache_set(self, key: str, quote: RateQuote) -> None:
        # Central banks publish during the day and correct later. The rate of a day that has only
        # just passed is not final, and "the nearest rate is yesterday's" must not last a year.
        day = quote.requested_date or quote.effective_date
        settled = quote.fetched_at.astimezone(UTC).date() - day > self.max_previous_gap
        timeout = self.physical_ttl_seconds if settled else self.recent_ttl_seconds
        try:
            cache.set(key, serialize_quote(quote), timeout=timeout)
        except Exception:
            logger.warning(
                "Historical FX cache write failed",
                extra={
                    "dependency": "cache",
                    "operation": "historical_quote",
                    "cache_operation": "set",
                    "outcome": "failure",
                },
                exc_info=True,
            )
