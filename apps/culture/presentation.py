from __future__ import annotations

from decimal import ROUND_FLOOR, Decimal

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.data_text import local_text
from apps.common.date_text import date_range_text
from apps.common.number_text import group_thousands
from apps.common.presentation.media_view_models import ImageViewModel
from apps.culture.calendar import CalendarContext, PublicHolidayContextItem
from apps.culture.fact_list import build_economic_facts, build_holiday_facts
from apps.culture.models import EconomicObservationStatus
from apps.culture.price_list import build_price_groups, confidence_text
from apps.culture.price_quality import WIDE_RANGE_RATIO
from apps.culture.services import DestinationContext, PurchaseEquivalent


def _money_text(value: Decimal, *, minor_units: int) -> str:
    return group_thousands(f"{value:.{minor_units}f}")


def _whole_count(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_FLOOR))


def _count_text(value: Decimal) -> str:
    return group_thousands(str(_whole_count(value)))


def purchase_count_text(value: PurchaseEquivalent) -> str:
    if value.status == "zero":
        return _("0 for this converted amount")
    if value.status == "below_one":
        return _("Less than 1")
    if value.status == "up_to":
        return _("Up to %(count_text)s") % {"count_text": _count_text(value.maximum_count)}
    lowest, highest = _count_text(value.minimum_count), _count_text(value.maximum_count)
    if value.status == "single" or lowest == highest:
        return _("About %(count_text)s") % {"count_text": highest}
    # "174–1047 coffees" reads as noise. The lower end alone is true and easy to picture.
    if value.maximum_count >= value.minimum_count * WIDE_RANGE_RATIO:
        return _("At least %(count_text)s") % {"count_text": lowest}
    return _("About %(count_text)s–%(count_text_2)s") % {
        "count_text": lowest,
        "count_text_2": highest,
    }


def economic_metric_component(metric) -> dict[str, object]:
    if metric.indicator == "inflation_yoy":
        sign = "+" if metric.value >= 0 else "\u2212"
        value_text = f"{sign}{group_thousands(str(abs(metric.value.quantize(Decimal('0.1')))))}%"
        label = _("Change in prices over a year")
        interpretation = _("Consumer prices")
    elif metric.indicator == "price_level_index":
        difference = (metric.value - 100).quantize(Decimal("1"))
        value_text = (
            (_("%(percent)s%% higher") if difference > 0 else _("%(percent)s%% lower"))
            % {"percent": abs(difference)}
            if difference
            else _("About the same")
        )
        label = _("Prices of everyday things")
        interpretation = _("Compared with the United States")
    else:
        value_text = str(metric.value)
        label = _("The wider economy")
        interpretation = metric.benchmark_label

    return {
        "indicator": metric.indicator,
        "label": label,
        "value_text": value_text,
        "interpretation": interpretation,
        "period": date_format(metric.period_start, "YEAR_MONTH_FORMAT")
        if metric.frequency == "monthly"
        else date_format(metric.period_start, "Y"),
        "status": str(EconomicObservationStatus(metric.observation_status).label),
        "is_final": metric.observation_status
        not in (EconomicObservationStatus.ESTIMATE, EconomicObservationStatus.PRELIMINARY),
        "source_name": metric.source_name,
        "source_url": metric.source_url,
        "source_dataset": metric.source_dataset,
    }


def holiday_calendar_component(calendar: CalendarContext | None) -> dict[str, object] | None:
    if calendar is None:
        return None

    def component(item: PublicHolidayContextItem) -> dict[str, object]:
        return {
            "name": local_text(item.name),
            "date": date_range_text(item.date, item.end_date, month="M"),
            "is_today": item.date == calendar.as_of,
            "note": item.note,
            "source_name": local_text(item.source_name),
            "source_url": item.source_url,
        }

    return {
        "today": [component(item) for item in calendar.today],
        "upcoming": [component(item) for item in calendar.upcoming],
        "window_days": calendar.window_days,
    }


def build_destination_context_component(
    context: DestinationContext,
    *,
    historical: bool,
    show_explore_nav: bool = True,
    hero_image: ImageViewModel | None = None,
    everyday_value_image: ImageViewModel | None = None,
    payment_culture_image: ImageViewModel | None = None,
    local_detail_image: ImageViewModel | None = None,
) -> dict[str, object]:
    prices = [
        {
            "label": price.label,
            "detail": price.detail,
            "category": price.category,
            "price_text": (
                f"{_money_text(price.amount_low, minor_units=price.currency_minor_units)}"
                + (
                    f"–{_money_text(price.amount_high, minor_units=price.currency_minor_units)}"
                    if price.amount_high is not None and price.amount_high != price.amount_low
                    else ""
                )
                + f" {price.currency_code}"
            ),
            "equivalent_text": purchase_count_text(price.equivalent),
            "scope": price.scope_label,
            "observed": date_format(price.observed_at, "YEAR_MONTH_FORMAT"),
            "source_class": price.source_class.replace("_", " ").capitalize(),
            "confidence": confidence_text(price.confidence),
            "source_name": price.source_name,
            "source_url": price.source_url,
        }
        for price in context.prices
    ]

    economic = None
    if context.economic is not None:
        inflation = (
            economic_metric_component(context.economic.inflation)
            if context.economic.inflation is not None
            else None
        )
        price_level = (
            economic_metric_component(context.economic.price_level)
            if context.economic.price_level is not None
            else None
        )
        economic = {
            "inflation": inflation,
            "price_level": price_level,
            "metric_count": int(inflation is not None) + int(price_level is not None),
        }

    calendar = holiday_calendar_component(context.calendar)

    payment = None
    if context.payment is not None:
        rows = [
            {"label": _("Cards"), "text": local_text(context.payment.payment_customs)},
            {"label": _("Cash"), "text": local_text(context.payment.cash_usage)},
            {"label": _("Cash machines"), "text": local_text(context.payment.atm_notes)},
            {"label": _("Tipping"), "text": local_text(context.payment.tipping)},
            {
                "label": _("Dynamic currency conversion"),
                "text": local_text(context.payment.dcc_warning),
            },
        ]
        payment = {
            "summary": local_text(context.payment.summary),
            "rows": [row for row in rows if row["text"].strip()],
            "source_name": context.payment.source_name,
            "source_url": context.payment.source_url,
            "verified": date_format(context.payment.verified_at, "SHORT_DATE_FORMAT"),
        }

    return {
        "country_code": context.country_code,
        "country_name": context.country_name,
        "has_content": context.has_content,
        "as_of": date_format(context.as_of, "SHORT_DATE_FORMAT"),
        "price_count": len(prices),
        "payment_verified": payment["verified"] if payment is not None else "",
        "hero_image": hero_image,
        "everyday_value_image": everyday_value_image if prices else None,
        "payment_culture_image": payment_culture_image if payment is not None else None,
        "local_detail_image": local_detail_image if prices or payment is not None else None,
        "prices": prices,
        "price_groups": build_price_groups(context.prices, equivalent_text=purchase_count_text),
        "payment": payment,
        "economic": economic,
        "economic_facts": build_economic_facts(economic),
        "holiday_facts": build_holiday_facts(calendar),
        "calendar": calendar,
        "historical_notice": (
            _("These are today's prices and payment habits, not those of the date you picked.")
            if historical
            else None
        ),
        "show_explore_nav": show_explore_nav,
    }
