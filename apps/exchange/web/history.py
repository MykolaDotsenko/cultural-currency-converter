from __future__ import annotations

import logging
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.device_time import last_day_with_a_rate
from apps.countries.models import Currency
from apps.exchange.domain import (
    ConversionRepresentationError,
    ConversionResult,
    HistoricalObservationUnavailable,
    HistoricalOutOfCoverage,
    RateQuote,
    RateSeriesGrouping,
    RateSeriesRangeError,
    convert_amount,
)
from apps.exchange.forms import HistoricalSeriesForm
from apps.exchange.providers.base import (
    FxProviderError,
    FxProviderInvalidPayload,
    FxProviderUnsupportedPair,
)
from apps.exchange.series_presentation import (
    build_rate_series_component,
    build_then_now_component,
)
from apps.exchange.services import quote_historical_conversion
from apps.exchange.web.common import is_htmx
from apps.media.models import MediaRole
from apps.media.presentation import select_media_for_display

if TYPE_CHECKING:
    from apps.common.presentation.media_view_models import ImageViewModel

logger = logging.getLogger("cultural_currency.exchange")


def _select_history_media(
    *,
    role: str,
    quote_currency: Currency | None,
    target_date=None,
) -> ImageViewModel | None:
    if quote_currency is None:
        return None
    try:
        selection = select_media_for_display(
            role=role,
            currency=quote_currency,
            target_date=target_date,
            aspect_ratio="3 / 2",
        )
    except (DatabaseError, ValueError) as exc:
        logger.warning(
            "Historical media lookup failed",
            extra={
                "exchange.currency": quote_currency.code,
                "media.role": role,
                "error_code": exc.__class__.__name__,
            },
        )
        return None
    return selection.image if selection is not None else None


def _build_then_now_enrichment(
    cleaned,
    series_result,
    *,
    base_currency: Currency | None,
    quote_currency: Currency | None,
    latest_gateway_factory,
    historical_gateway_factory,
    quote_conversion_fn,
    compare_historical_to_latest_fn,
):
    if base_currency is None or quote_currency is None:
        return None, _("We cannot compare this with the newest rate yet.")

    amount = cleaned.get("amount_decimal")
    comparison_amount_error = cleaned.get("comparison_amount_error")

    historical_amount = amount if amount is not None else Decimal("1")
    requested_date = cleaned.get("requested_date") or cleaned["selected_date"]
    series = series_result.series
    if series.grouping is not RateSeriesGrouping.DAILY:
        if amount is None:
            return None, comparison_amount_error
        # The chart shows averages. The day itself needs its own rate.
        try:
            historical = quote_historical_conversion(
                amount=amount,
                base_currency=series.base_currency,
                quote_currency=series.quote_currency,
                quote_minor_units=quote_currency.minor_units,
                requested_date=cleaned["selected_date"],
                gateway=historical_gateway_factory,
                current_date=last_day_with_a_rate(),
            )
        except (FxProviderError, HistoricalObservationUnavailable, ConversionRepresentationError):
            return None, _("We cannot compare then and now right now. The chart is still correct.")
        return _compare_with_today(
            cleaned,
            historical,
            base_currency=base_currency,
            quote_currency=quote_currency,
            latest_gateway_factory=latest_gateway_factory,
            quote_conversion_fn=quote_conversion_fn,
            compare_historical_to_latest_fn=compare_historical_to_latest_fn,
        )

    exact_series_point = series.point_covering(cleaned["selected_date"])
    if exact_series_point is None:
        return (
            None,
            _("We cannot compare then and now, because the chosen date is not in this chart."),
        )

    historical_quote = RateQuote(
        base_currency=series.base_currency,
        quote_currency=series.quote_currency,
        rate=exact_series_point.rate,
        requested_date=requested_date,
        effective_date=exact_series_point.observation_date,
        fetched_at=series.fetched_at,
        # The points of a series do not carry their sources.
        provider_policy=replace(series.provider_policy, include_attribution=False),
        provider_keys=exact_series_point.provider_keys,
        historical=True,
        observation_granularity=series.observation_granularity,
    )
    try:
        historical_output = convert_amount(
            historical_amount,
            historical_quote,
            minor_units=quote_currency.minor_units,
        )
    except ConversionRepresentationError:
        return (
            None,
            _("The rate of that day is too small to compare."),
        )

    historical = ConversionResult(
        input_amount=historical_amount,
        output_amount=historical_output,
        quote=historical_quote,
        stale=series_result.stale,
    )

    if comparison_amount_error:
        return None, comparison_amount_error
    if amount is None:
        return None, None
    return _compare_with_today(
        cleaned,
        historical,
        base_currency=base_currency,
        quote_currency=quote_currency,
        latest_gateway_factory=latest_gateway_factory,
        quote_conversion_fn=quote_conversion_fn,
        compare_historical_to_latest_fn=compare_historical_to_latest_fn,
    )


def _compare_with_today(
    cleaned,
    historical: ConversionResult,
    *,
    base_currency: Currency,
    quote_currency: Currency,
    latest_gateway_factory,
    quote_conversion_fn,
    compare_historical_to_latest_fn,
):
    inactive = [
        currency.code for currency in (base_currency, quote_currency) if not currency.is_active
    ]
    if inactive:
        codes = ", ".join(inactive)
        return (
            None,
            _("There is no rate for today, because %(codes)s is no longer in use.")
            % {"codes": codes},
        )

    try:
        latest = quote_conversion_fn(
            amount=historical.input_amount,
            base_currency=cleaned["base"],
            quote_currency=cleaned["quote"],
            quote_minor_units=quote_currency.minor_units,
            gateway=latest_gateway_factory(),
        )
        comparison = compare_historical_to_latest_fn(historical, latest)
    except FxProviderError:
        return (
            None,
            _("We cannot compare with the newest rate right now. The chart is still correct."),
        )
    except ConversionRepresentationError:
        return (
            None,
            _("One of the two rates is too small to compare."),
        )

    return (
        build_then_now_component(
            comparison,
            base_minor_units=base_currency.minor_units,
            quote_minor_units=quote_currency.minor_units,
        ),
        None,
    )


def _series_error(exc: Exception) -> tuple[int, dict[str, str]]:
    if isinstance(exc, HistoricalObservationUnavailable):
        return 422, {
            "title": _("The chart cannot be shown for this date."),
            "detail": (
                _("This date is too far from a published rate. Your conversion is not changed.")
            ),
        }
    if isinstance(exc, (RateSeriesRangeError, HistoricalOutOfCoverage)):
        return 422, {
            "title": _("Choose another period."),
            "detail": str(exc),
        }
    if isinstance(exc, FxProviderUnsupportedPair):
        return 422, {
            "title": _("We have no rate history for these two currencies."),
            "detail": _("You can still convert money for one date."),
        }
    if isinstance(exc, FxProviderInvalidPayload):
        return 502, {
            "title": _("The rate source sent data we cannot use."),
            "detail": _("Your conversion is not changed. Try the chart again later."),
        }
    return 503, {
        "title": _("We cannot show the chart right now."),
        "detail": _("Your conversion is not changed. Try the chart again later."),
    }


@require_GET
def historical_series_view(
    request: HttpRequest,
    *,
    series_gateway_factory,
    latest_gateway_factory,
    historical_gateway_factory,
    get_rate_series_fn,
    quote_conversion_fn,
    compare_historical_to_latest_fn,
) -> HttpResponse:
    form = HistoricalSeriesForm(request.GET)
    component = None
    error = None
    response_status = 200

    if form.is_valid():
        cleaned = form.cleaned_data
        try:
            result = get_rate_series_fn(
                base_currency=cleaned["base"],
                quote_currency=cleaned["quote"],
                start_date=cleaned["start_date_resolved"],
                end_date=cleaned["end_date_resolved"],
                gateway=series_gateway_factory,
                current_date=last_day_with_a_rate(),
            )
            currencies = {
                currency.code: currency
                for currency in Currency.objects.filter(
                    code__in=(cleaned["base"], cleaned["quote"])
                )
            }
            base_currency = currencies.get(cleaned["base"])
            quote_currency = currencies.get(cleaned["quote"])
            then_now, comparison_notice = _build_then_now_enrichment(
                cleaned,
                result,
                base_currency=base_currency,
                quote_currency=quote_currency,
                latest_gateway_factory=latest_gateway_factory,
                historical_gateway_factory=historical_gateway_factory,
                quote_conversion_fn=quote_conversion_fn,
                compare_historical_to_latest_fn=compare_historical_to_latest_fn,
            )
            then_media = (
                _select_history_media(
                    role=MediaRole.COMPARISON_THEN,
                    quote_currency=quote_currency,
                    target_date=cleaned["selected_date"],
                )
                if then_now is not None
                else None
            )
            now_media = (
                _select_history_media(
                    role=MediaRole.COMPARISON_NOW,
                    quote_currency=quote_currency,
                )
                if then_now is not None
                else None
            )
            timeline_media = _select_history_media(
                role=MediaRole.HISTORICAL_TIMELINE,
                quote_currency=quote_currency,
                target_date=cleaned["selected_date"],
            )
            component = build_rate_series_component(
                result,
                selected_date=cleaned["selected_date"],
                requested_date=cleaned.get("requested_date"),
                period=cleaned["period"],
                amount=cleaned.get("amount_decimal"),
                then_now=then_now,
                then_media=then_media,
                now_media=now_media,
                timeline_media=timeline_media,
                comparison_notice=comparison_notice,
            )
        except (
            RateSeriesRangeError,
            HistoricalObservationUnavailable,
            HistoricalOutOfCoverage,
            FxProviderError,
        ) as exc:
            response_status, error = _series_error(exc)
    else:
        response_status = 422
        error = {
            "title": _("We cannot draw this chart."),
            "detail": _("Check the two currencies, the date and the range."),
        }

    context = {
        "series_form": form,
        "series_component": component,
        "series_error": error,
    }
    fragment = is_htmx(request)
    template = (
        "components/converter/rate_series.html" if fragment else "pages/historical_series.html"
    )
    response = render(request, template, context, status=response_status)
    patch_vary_headers(response, ["HX-Request"])
    return response
