from __future__ import annotations

from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.number_text import group_thousands, lost_in_rounding, plain_amount
from apps.common.presentation.media_view_models import ImageViewModel
from apps.common.rate_sources import rate_sources_text
from apps.exchange.domain import (
    ConversionResult,
    ProviderPolicyMode,
    RateSeries,
    RateSeriesGrouping,
    RateSeriesResult,
    ThenNowComparison,
)
from apps.exchange.period_text import grouping_text, period_text, point_text


def _rate_value(value) -> str:
    """The rate for a program: the chart reads it, so it is the same in every language."""

    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _rate_text(value) -> str:
    return group_thousands(_rate_value(value))


def _series_url(
    *,
    base: str,
    quote: str,
    selected_date,
    requested_date,
    period: str,
    amount=None,
    start_date=None,
    end_date=None,
) -> str:
    params = {
        "base": base,
        "quote": quote,
        "selected_date": selected_date.isoformat(),
        "period": period,
    }
    if requested_date is not None:
        params["requested_date"] = requested_date.isoformat()
    if amount is not None:
        params["amount"] = format(amount, "f")
    if start_date is not None:
        params["start_date"] = start_date.isoformat()
    if end_date is not None:
        params["end_date"] = end_date.isoformat()
    return f"{reverse('historical_series')}?{urlencode(params)}"


def build_then_now_component(
    comparison: ThenNowComparison,
    *,
    base_minor_units: int,
    quote_minor_units: int,
) -> dict[str, object]:
    historical = comparison.historical
    latest = comparison.latest
    difference = comparison.rate_difference_percent
    magnitude = abs(difference)
    input_text = group_thousands(f"{historical.input_amount:.{base_minor_units}f}")

    def sum_text(result: ConversionResult) -> str:
        smallest = lost_in_rounding(result.input_amount, result.output_amount)
        if smallest:
            return f"< {smallest}"
        return f"≈ {group_thousands(f'{result.output_amount:.{quote_minor_units}f}')}"

    if difference > 0:
        difference_text = _(
            "Today %(input_text)s %(base_currency)s gives about %(magnitude)s%% "
            "more %(quote_currency)s than on that day."
        ) % {
            "quote_currency": latest.quote.quote_currency,
            "input_text": input_text,
            "base_currency": latest.quote.base_currency,
            "magnitude": _rate_text(magnitude),
        }
    elif difference < 0:
        difference_text = _(
            "Today %(input_text)s %(base_currency)s gives about %(magnitude)s%% "
            "less %(quote_currency)s than on that day."
        ) % {
            "quote_currency": latest.quote.quote_currency,
            "input_text": input_text,
            "base_currency": latest.quote.base_currency,
            "magnitude": _rate_text(magnitude),
        }
    else:
        difference_text = _(
            "Today %(input_text)s %(base_currency)s gives the same "
            "%(quote_currency)s as on that day."
        ) % {
            "quote_currency": latest.quote.quote_currency,
            "input_text": input_text,
            "base_currency": latest.quote.base_currency,
        }

    return {
        "input_amount": input_text,
        "base_currency": historical.quote.base_currency,
        "quote_currency": historical.quote.quote_currency,
        "then": {
            "date_label": date_format(historical.quote.effective_date, "SHORT_DATE_FORMAT"),
            "output_amount": sum_text(historical),
            "rate": _rate_text(historical.quote.rate),
            "providers": rate_sources_text(historical.quote.provider_keys),
        },
        "latest": {
            "date_label": date_format(latest.quote.effective_date, "SHORT_DATE_FORMAT"),
            "output_amount": sum_text(latest),
            "rate": _rate_text(latest.quote.rate),
            "providers": rate_sources_text(latest.quote.provider_keys),
            "stale": latest.stale,
        },
        "difference_percent": _rate_text(difference),
        "difference_text": difference_text,
    }


def _timeline_landmarks(
    points,
    selected,
    *,
    grouping: RateSeriesGrouping = RateSeriesGrouping.DAILY,
    lowest=None,
    highest=None,
) -> list[dict[str, object]]:
    if not points:
        return []

    daily = grouping is RateSeriesGrouping.DAILY
    landmarks = []
    last_index = len(points) - 1
    for index, point in enumerate(points):
        roles = []
        if index == 0:
            roles.append(_("First day") if daily else _("Start"))
        if point is selected:
            roles.append(_("Chosen date"))
        # A rate that never moved has no lowest or highest day.
        if lowest is not None and highest is not None and lowest.rate != highest.rate:
            if point.observation_date == lowest.observation_date:
                roles.append(_("Lowest"))
            if point.observation_date == highest.observation_date:
                roles.append(_("Highest"))
        if index == last_index:
            roles.append(_("Last day") if daily else _("End"))
        if not roles:
            continue
        landmarks.append(
            {
                "label": " · ".join(roles),
                "date": point.observation_date,
                "date_label": point_text(point.observation_date, grouping),
                "date_iso": point.observation_date.isoformat(),
                "rate": _rate_text(point.rate),
                "selected": point is selected,
                "provider_keys": rate_sources_text(point.provider_keys),
            }
        )
    return landmarks


def _series_summary(series: RateSeries) -> str:
    lowest, highest = series.minimum_point, series.maximum_point
    if lowest is None or highest is None:
        return _("No rates were published in this range.")
    text = (
        _(
            "From %(date_format)s to %(date_format_2)s one %(base_currency)s was "
            "worth %(rate_text)s to %(rate_text_2)s %(quote_currency)s."
        )
        if series.grouping is RateSeriesGrouping.DAILY
        else _(
            "From %(date_format)s to %(date_format_2)s one %(base_currency)s was on average "
            "worth %(rate_text)s to %(rate_text_2)s %(quote_currency)s."
        )
    )
    form = "Y" if series.grouping is RateSeriesGrouping.MONTH else "SHORT_DATE_FORMAT"
    return text % {
        "date_format": date_format(series.points[0].observation_date, form),
        "date_format_2": date_format(series.points[-1].observation_date, form),
        "rate_text": _rate_text(lowest.rate),
        "rate_text_2": _rate_text(highest.rate),
        "quote_currency": series.quote_currency,
        "base_currency": series.base_currency,
    }


def _series_sources(series: RateSeries) -> str:
    """The service names the sources of one rate, not of a whole series."""

    keys = sorted({key.upper() for point in series.points for key in point.provider_keys})
    if keys:
        return ", ".join(keys)
    if series.points and series.provider_policy.mode is ProviderPolicyMode.BLEND:
        return _("Frankfurter: the average of what central banks publish")
    return _("Source not named")


def build_rate_series_component(
    result: RateSeriesResult,
    *,
    selected_date,
    requested_date=None,
    period: str,
    amount=None,
    then_now: dict[str, object] | None = None,
    then_media: ImageViewModel | None = None,
    now_media: ImageViewModel | None = None,
    timeline_media: ImageViewModel | None = None,
    comparison_notice: str | None = None,
) -> dict[str, object]:
    series = result.series
    daily = series.grouping is RateSeriesGrouping.DAILY
    chosen = series.point_covering(selected_date)
    points = [
        {
            "date": point.observation_date,
            "date_label": point_text(point.observation_date, series.grouping),
            "date_iso": point.observation_date.isoformat(),
            "rate": _rate_text(point.rate),
            "rate_value": _rate_value(point.rate),
            "selected": point is chosen,
            "provider_keys": rate_sources_text(point.provider_keys),
        }
        for point in series.points
    ]

    minimum = series.minimum_point
    maximum = series.maximum_point
    last = series.points[-1] if series.points else None
    # The average of a week or a month is not the rate of any one day.
    selected_point = chosen if daily else None

    # A historical observation is only a source-backed navigation starting point.
    # Never embed an observed rate in the URL: the converter must independently
    # validate the pair, amount and historical date on the user's explicit request.
    historical_replay_url = None
    if chosen is not None and amount is not None:
        replay_params = {
            "convert": "1",
            "rate_mode": "historical",
            "requested_date": selected_date.isoformat(),
            "source_country": "",
            "source_currency": series.base_currency,
            "destination_country": "",
            "destination_currency": series.quote_currency,
            "amount": format(amount, "f"),
        }
        historical_replay_url = f"{reverse('converter')}?{urlencode(replay_params)}"

    period_links = []
    for key, label in (
        ("1y", _("1 year")),
        ("5y", _("5 years")),
        ("10y", _("10 years")),
    ):
        period_links.append(
            {
                "key": key,
                "label": label,
                "active": period == key,
                "url": _series_url(
                    base=series.base_currency,
                    quote=series.quote_currency,
                    selected_date=selected_date,
                    requested_date=requested_date,
                    period=key,
                    amount=amount,
                ),
            }
        )

    return {
        "id": "historical-trend",
        "pair": f"{series.base_currency} → {series.quote_currency}",
        "base_currency": series.base_currency,
        "quote_currency": series.quote_currency,
        "selected_date": selected_date,
        "selected_date_label": date_format(selected_date, "SHORT_DATE_FORMAT"),
        "requested_date": requested_date,
        "requested_date_label": (
            date_format(requested_date, "SHORT_DATE_FORMAT") if requested_date is not None else None
        ),
        "period": period,
        "period_links": period_links,
        "amount": format(amount, "f") if amount is not None else None,
        "amount_text": plain_amount(amount) if amount is not None else None,
        "start_date": series.start_date,
        "start_date_iso": series.start_date.isoformat(),
        "end_date": series.end_date,
        "end_date_iso": series.end_date.isoformat(),
        "grouping": grouping_text(series.grouping),
        "observation_granularity": period_text(series.observation_granularity),
        "stale": result.stale,
        "points": points,
        "point_count": len(points),
        "timeline_landmarks": _timeline_landmarks(
            series.points,
            chosen,
            grouping=series.grouping,
            lowest=minimum,
            highest=maximum,
        ),
        "chart_payload": {
            "pair": f"{series.base_currency} → {series.quote_currency}",
            "baseCurrency": series.base_currency,
            "quoteCurrency": series.quote_currency,
            "selectedDate": selected_date.isoformat(),
            "labels": [point["date_label"] for point in points],
            "dates": [point["date_iso"] for point in points],
            "rates": [point["rate_value"] for point in points],
            "selectedIndex": next(
                (index for index, point in enumerate(points) if point["selected"]),
                None,
            ),
        },
        "then_now": then_now,
        "then_media": then_media if then_now is not None else None,
        "now_media": now_media if then_now is not None else None,
        "timeline_media": timeline_media,
        "comparison_notice": comparison_notice,
        "historical_replay_url": historical_replay_url,
        "selected_point": (
            {
                "date_label": date_format(selected_point.observation_date, "SHORT_DATE_FORMAT"),
                "rate": _rate_text(selected_point.rate),
            }
            if selected_point is not None
            else None
        ),
        "last_point": (
            {
                "date_label": point_text(last.observation_date, series.grouping),
                "rate": _rate_text(last.rate),
            }
            if last is not None
            else None
        ),
        "minimum": (
            {
                "date_label": point_text(minimum.observation_date, series.grouping),
                "rate": _rate_text(minimum.rate),
            }
            if minimum is not None
            else None
        ),
        "maximum": (
            {
                "date_label": point_text(maximum.observation_date, series.grouping),
                "rate": _rate_text(maximum.rate),
            }
            if maximum is not None
            else None
        ),
        "providers": _series_sources(series),
        "daily": daily,
        "names_sources": any(point.provider_keys for point in series.points),
        "summary": _series_summary(series),
        "custom_url": _series_url(
            base=series.base_currency,
            quote=series.quote_currency,
            selected_date=selected_date,
            requested_date=requested_date,
            period="custom",
            amount=amount,
            start_date=series.start_date,
            end_date=series.end_date,
        ),
    }
