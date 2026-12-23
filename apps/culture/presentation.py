from __future__ import annotations

from decimal import ROUND_FLOOR, Decimal

from django.utils.formats import date_format

from apps.common.number_text import group_thousands
from apps.common.presentation.media_view_models import ImageViewModel
from apps.culture.fact_list import build_economic_facts, build_holiday_facts
from apps.culture.price_list import build_price_groups
from apps.culture.services import DestinationContext, PurchaseEquivalent


def _money_text(value: Decimal, *, minor_units: int) -> str:
    return f"{value:.{minor_units}f}"


# From this spread on, both ends together say less than the lower end alone.
_WIDE_RANGE_RATIO = 3


def _whole_count(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_FLOOR))


def _count_text(value: Decimal) -> str:
    return group_thousands(str(_whole_count(value)))


def purchase_count_text(value: PurchaseEquivalent) -> str:
    if value.status == "zero":
        return "0 for this converted amount"
    if value.status == "below_one":
        return "Less than 1"
    if value.status == "up_to":
        return f"Up to {_count_text(value.maximum_count)}"
    if value.status == "single":
        return f"About {_count_text(value.maximum_count)}"
    # "174–1047 coffees" reads as noise. The lower end alone is true and easy to picture.
    if value.maximum_count >= value.minimum_count * _WIDE_RANGE_RATIO:
        return f"At least {_count_text(value.minimum_count)}"
    return f"About {_count_text(value.minimum_count)}–{_count_text(value.maximum_count)}"


def economic_metric_component(metric) -> dict[str, object]:
    if metric.indicator == "inflation_yoy":
        value_text = f"{metric.value.quantize(Decimal('0.1'))}%"
        label = "Change in prices over a year"
        interpretation = "Consumer prices"
    elif metric.indicator == "price_level_index":
        value_text = f"{metric.value.quantize(Decimal('0.1'))}"
        label = "Price level"
        interpretation = metric.benchmark_label or "Published benchmark = 100"
    elif metric.indicator == "price_level_ratio":
        value_text = f"{metric.value.quantize(Decimal('0.01'))}"
        label = "Price level"
        interpretation = metric.benchmark_label or "Published benchmark ratio"
    else:
        value_text = str(metric.value)
        label = "Economic context"
        interpretation = metric.benchmark_label

    return {
        "indicator": metric.indicator,
        "label": label,
        "value_text": value_text,
        "interpretation": interpretation,
        "period": date_format(metric.period_start, "M Y")
        if metric.frequency == "monthly"
        else date_format(metric.period_start, "Y"),
        "status": metric.observation_status.replace("_", " ").capitalize(),
        "source_name": metric.source_name,
        "source_url": metric.source_url,
        "source_dataset": metric.source_dataset,
    }


def holiday_item_component(item, *, as_of) -> dict[str, object]:
    return {
        "name": item.name,
        "date": date_format(item.date, "j M Y"),
        "is_today": item.date == as_of,
        # Every date here is a public holiday already; name only the unusual kinds.
        "types": ", ".join(kind for kind in item.holiday_types if kind != "Public"),
        "source_name": item.source_name,
        "source_url": item.source_url,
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
            "observed": date_format(price.observed_at, "M Y"),
            "source_class": price.source_class.replace("_", " ").capitalize(),
            "confidence": price.confidence.capitalize(),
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

    calendar = None
    if context.calendar is not None:
        calendar = {
            "today": [
                holiday_item_component(item, as_of=context.calendar.as_of)
                for item in context.calendar.today
            ],
            "upcoming": [
                holiday_item_component(item, as_of=context.calendar.as_of)
                for item in context.calendar.upcoming
            ],
            "window_days": context.calendar.window_days,
        }

    payment = None
    if context.payment is not None:
        rows = [
            {"label": "Cards", "text": context.payment.payment_customs},
            {"label": "Cash", "text": context.payment.cash_usage},
            {"label": "ATMs", "text": context.payment.atm_notes},
            {"label": "Tipping", "text": context.payment.tipping},
            {"label": "Dynamic currency conversion", "text": context.payment.dcc_warning},
        ]
        payment = {
            "summary": context.payment.summary,
            "rows": [row for row in rows if row["text"].strip()],
            "source_name": context.payment.source_name,
            "source_url": context.payment.source_url,
            "verified": date_format(context.payment.verified_at, "j M Y"),
        }

    return {
        "country_code": context.country_code,
        "country_name": context.country_name,
        "has_content": context.has_content,
        "as_of": date_format(context.as_of, "j M Y"),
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
            "These are today's prices and payment habits, not those of the date you picked."
            if historical
            else None
        ),
        "show_explore_nav": show_explore_nav,
    }
