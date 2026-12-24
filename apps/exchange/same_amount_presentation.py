from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.data_text import local_text
from apps.common.number_text import group_thousands, shorten_rate
from apps.common.rate_sources import rate_sources_text
from apps.common.result_link import result_url
from apps.countries.scene_presentation import place_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.presentation import purchase_count_text
from apps.culture.price_list import confidence_text
from apps.culture.services import TypicalPriceContext
from apps.exchange.same_amount import SameAmountAcrossDestinations, SameAmountDestinationSnapshot


def _sum_text(value: Decimal, *, minor_units: int) -> str:
    return _money_text(value, minor_units=0 if value == value.to_integral_value() else minor_units)


def _money_text(value: Decimal, *, minor_units: int) -> str:
    return group_thousands(f"{value:.{minor_units}f}")


def _converter_url(
    item: SameAmountDestinationSnapshot,
    *,
    source_currency_code: str,
    source_amount: Decimal,
) -> str:
    params = {
        "convert": "1",
        "amount": format(source_amount, "f"),
        "source_currency": source_currency_code,
        "destination_country": item.country_code,
        "destination_currency": item.currency_code,
        "rate_mode": "latest",
    }
    if item.city_slug:
        params["destination_city_slug"] = item.city_slug
    return result_url(params)


def _budget_url(item: SameAmountDestinationSnapshot) -> str:
    return f"{reverse('destination_mode')}?{urlencode({'destination': item.token})}"


def _price_line(price: TypicalPriceContext) -> dict[str, str]:
    low = _money_text(price.amount_low, minor_units=price.currency_minor_units)
    high = (
        _money_text(price.amount_high, minor_units=price.currency_minor_units)
        if price.amount_high is not None and price.amount_high != price.amount_low
        else ""
    )
    return {
        "category": price.label,
        "count": purchase_count_text(price.equivalent),
        "price": f"{low}\u2013{high} {price.currency_code}"
        if high
        else f"{low} {price.currency_code}",
        "scope": price.city or _("Whole country"),
        "observed": date_format(price.observed_at, "YEAR_MONTH_FORMAT"),
        "confidence": confidence_text(price.confidence).lower(),
        "source_name": price.source_name,
        "source_url": price.source_url,
    }


def _destination_component(
    item: SameAmountDestinationSnapshot,
    *,
    source_currency_code: str,
    source_amount: Decimal,
) -> dict[str, object]:
    conversion = item.context.conversion
    quote = conversion.quote
    payment = item.context.payment_guidance
    prices = tuple(_price_line(price) for price in item.context.local_value[:3])

    city_profile_url = ""
    if item.city_slug:
        city_profile_url = reverse(
            "city_money_profile",
            kwargs={
                "country_code": item.country_code,
                "city_slug": item.city_slug,
            },
        )

    return {
        "token": item.token,
        "scope_label": item.scope_label,
        "country_code": item.country_code,
        "scene": place_scene_component(item.country_code, item.city_slug),
        "city_slug": item.city_slug,
        "currency_code": item.currency_code,
        "output_amount": _sum_text(conversion.output_amount, minor_units=item.minor_units),
        "rate": shorten_rate(quote.rate),
        "theme": country_theme_key(item.country_code),
        "effective_date": date_format(quote.effective_date, "SHORT_DATE_FORMAT"),
        "provider": rate_sources_text(quote.provider_keys) or _("Source not named"),
        "same_currency": quote.base_currency == quote.quote_currency,
        "stale": conversion.stale,
        "context_state": item.context.destination_state.value,
        "prices": prices,
        "payment_summary": local_text(payment.summary) if payment is not None else "",
        "payment_customs": local_text(payment.payment_customs) if payment is not None else "",
        "cash_usage": local_text(payment.cash_usage) if payment is not None else "",
        "atm_notes": local_text(payment.atm_notes) if payment is not None else "",
        "tipping": local_text(payment.tipping) if payment is not None else "",
        "dcc_warning": local_text(payment.dcc_warning) if payment is not None else "",
        "payment_source_name": payment.source_name if payment is not None else "",
        "payment_source_url": payment.source_url if payment is not None else "",
        "payment_verified_at": (
            date_format(payment.verified_at, "SHORT_DATE_FORMAT") if payment is not None else ""
        ),
        "context_as_of": date_format(item.context.as_of, "SHORT_DATE_FORMAT"),
        "converter_url": _converter_url(
            item,
            source_currency_code=source_currency_code,
            source_amount=source_amount,
        ),
        "budget_url": _budget_url(item),
        "city_profile_url": city_profile_url,
    }


def build_same_amount_component(
    result: SameAmountAcrossDestinations,
    *,
    source_minor_units: int,
    failed_destinations: tuple[dict[str, str], ...] = (),
    destination_order: tuple[str, ...] = (),
) -> dict[str, object]:
    """Build premium descriptive cards without ranking or reordering destinations."""

    destinations = tuple(
        _destination_component(
            item,
            source_currency_code=result.source_currency_code,
            source_amount=result.source_amount,
        )
        for item in result.destinations
    )

    success_by_token = {str(item["token"]): {**item, "available": True} for item in destinations}
    failure_by_token = {
        str(item["token"]): {**item, "available": False} for item in failed_destinations
    }
    item_by_token = {**success_by_token, **failure_by_token}

    if destination_order:
        if set(destination_order) != set(item_by_token) or len(destination_order) != len(
            item_by_token
        ):
            raise ValueError(
                "Same-amount presentation order must match every rendered destination."
            )
        items = tuple(item_by_token[token] for token in destination_order)
    else:
        items = tuple(success_by_token.values()) + tuple(failure_by_token.values())

    return {
        "source_amount": _sum_text(result.source_amount, minor_units=source_minor_units),
        "source_currency_code": result.source_currency_code,
        "destinations": destinations,
        "failed_destinations": failed_destinations,
        "items": items,
        "partial": bool(failed_destinations),
    }
