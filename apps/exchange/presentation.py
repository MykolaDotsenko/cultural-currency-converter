from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from apps.common.number_text import group_thousands
from apps.countries.scene_presentation import build_country_scene_map, country_scene_component
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.time_machine_presentation import conversion_time_link, daily_trip_component
from apps.exchange.ai.intents import available_explanation_intents
from apps.exchange.budget_presentation import build_budget_component
from apps.exchange.budget_snapshot import build_budget_context_snapshot_token
from apps.exchange.domain import ConversionResult, ObservationGranularity
from apps.exchange.forms import (
    CurrentConversionForm,
    PaymentEstimateForm,
    comparison_destination_handoff_supported,
)
from apps.exchange.money_context import MoneyContext
from apps.exchange.result_summary import (
    build_smart_result_summary,
    build_supporting_money_insights,
)
from apps.exchange.share_snapshot import build_conversion_share_token
from apps.exchange.trusted_snapshot import build_trusted_conversion_snapshot_token


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _money_text(value: Decimal, *, minor_units: int) -> str:
    return f"{value:.{minor_units}f}"


def _grouped_money_text(value: Decimal, *, minor_units: int) -> str:
    return group_thousands(_money_text(value, minor_units=minor_units))


def _selected_value(form: CurrentConversionForm, field_name: str) -> str:
    value = form[field_name].value()
    return str(value or "").upper()


def _selection_context(form: CurrentConversionForm, side: str) -> dict[str, str]:
    country_code = _selected_value(form, f"{side}_country")
    currency_code = _selected_value(form, f"{side}_currency")
    country = form.country_for_code(country_code)
    currency = form.currency_for_code(currency_code)
    theme_profile = country_theme_profile(country.iso2) if country else None

    return {
        "country_code": country.iso2 if country else "",
        "country_name": country.name if country else "No country context",
        "currency_code": currency.code if currency else currency_code,
        "currency_name": currency.name if currency else "Choose currency",
        "theme": country_theme_key(country.iso2) if country else "",
        "scene": country_scene_component(country.iso2) if country else None,
        "atmosphere": theme_profile.atmosphere if theme_profile else "",
        "editorial_cue": (
            theme_profile.editorial_cues[0]
            if theme_profile is not None and theme_profile.editorial_cues
            else ""
        ),
    }


def _purchase_value_label(equivalent) -> str:
    if equivalent.status == "zero":
        return "0"
    if equivalent.status == "below_one":
        return "Less than 1"
    if equivalent.status == "up_to":
        return f"Up to {int(equivalent.maximum_count)}"
    if equivalent.status == "single":
        return f"About {int(equivalent.maximum_count)}"
    if equivalent.status == "range":
        return f"About {int(equivalent.minimum_count)}–{int(equivalent.maximum_count)}"
    return "Approximate"


def _build_decision_cards(
    result: ConversionResult,
    *,
    money_context: MoneyContext | None,
    payment_available: bool,
    budget_available: bool,
) -> tuple[dict[str, object], ...]:
    """Build the four fast decision cards shown immediately after a current conversion.

    The cards summarize already-reviewed or explicitly unknown state. They never
    create a new rate, price, fee, affordability judgement or recommendation.
    """

    if result.quote.historical:
        return ()

    same_currency = result.quote.base_currency == result.quote.quote_currency
    destination_context = (
        money_context.destination_context
        if money_context is not None and money_context.conversion == result
        else None
    )
    prices = money_context.local_value if money_context is not None else ()
    payment = money_context.payment_guidance if money_context is not None else None

    local_items = tuple(
        {
            "label": price.label,
            "value": _purchase_value_label(price.equivalent),
        }
        for price in prices[:2]
    )
    local_value_card = {
        "kind": "local-value",
        "eyebrow": "Local buying power",
        "title": "What this buys",
        "text": (
            "Reviewed local price anchors turn the converted amount into everyday reference points."
            if local_items
            else "Reviewed everyday-price anchors are not available for this destination yet."
        ),
        "items": local_items,
        "available": bool(local_items),
        "href": "#local-context-details" if local_items else "",
        "cta": "See price evidence" if local_items else "",
    }

    payment_card = {
        "kind": "payment-reality",
        "eyebrow": "Real-world payment",
        "title": "Payment reality",
        "text": (
            "No FX conversion is needed for this same-currency amount. Card, ATM or merchant fees "
            "can still exist independently of the 1:1 currency relationship."
            if same_currency
            else (
                "The result above is a reference rate. Your card, ATM or merchant may use a different "
                "rate or add explicit fees."
            )
        ),
        "items": (),
        "available": payment_available,
        "href": "#payment-estimate-region" if payment_available else "",
        "cta": "Calculate with my fees" if payment_available else "",
    }

    payment_summary = ""
    payment_meta = ""
    if payment is not None:
        payment_summary = payment.summary.strip() or payment.payment_customs.strip()
        payment_meta = (
            f"Reviewed {date_format(payment.verified_at, 'j M Y')} · {payment.source_name}"
        )
    money_tips_card = {
        "kind": "money-tips",
        "eyebrow": "Local money behaviour",
        "title": "Money tips",
        "text": (
            payment_summary
            if payment_summary
            else "Reviewed cash, card, ATM and tipping guidance is not available for this destination yet."
        ),
        "items": (),
        "meta": payment_meta,
        "available": bool(payment_summary),
        "href": "#local-context-details" if payment_summary else "",
        "cta": "See payment guidance" if payment_summary else "",
    }

    budget_card = {
        "kind": "budget",
        "eyebrow": "Trip planning",
        "title": "Budget meaning",
        "text": (
            "Add trip length and travellers to compare this amount with a small, sourced local reference basket."
            if budget_available
            else (
                "Budget interpretation appears when the destination has enough reviewed everyday-price evidence."
                if destination_context is not None
                else "Choose a destination with reviewed local context to interpret this amount as a trip budget."
            )
        ),
        "items": (),
        "available": budget_available,
        "href": "#budget-interpretation-region" if budget_available else "",
        "cta": "Interpret this budget" if budget_available else "",
    }

    return (local_value_card, payment_card, money_tips_card, budget_card)


def _current_result_next_steps(
    result: ConversionResult,
    *,
    destination_country_code: str,
    destination_city_slug: str,
    comparison_available: bool,
    payment_available: bool,
    budget_available: bool,
) -> tuple[dict[str, str], ...]:
    """Route verified current-result inputs to existing actions, never rates or fees."""

    if result.quote.historical:
        return ()

    steps: list[dict[str, str]] = []
    if payment_available:
        steps.append(
            {
                "kind": "payment",
                "label": "Estimate a payment",
                "detail": "Test explicit card or bank fees against this reference rate.",
                "href": "#payment-estimate-region",
                "cta": "Adjust fees",
            }
        )
    if budget_available:
        steps.append(
            {
                "kind": "budget",
                "label": "Build a trip budget",
                "detail": "Use reviewed local prices, then save a scenario if you choose.",
                "href": "#budget-interpretation-region",
                "cta": "Plan the budget",
            }
        )
    if comparison_available:
        destination_token = (
            f"{destination_country_code}:{destination_city_slug}"
            if destination_city_slug
            else destination_country_code
        )
        params = {
            "amount": format(result.input_amount, "f"),
            "source_currency": result.quote.base_currency,
            "left_destination": destination_token,
        }
        steps.append(
            {
                "kind": "compare",
                "label": "Compare another place",
                "detail": "Carry only your starting amount and chosen place into a new comparison.",
                "href": f"{reverse('destination_comparison')}?{urlencode(params)}",
                "cta": "Choose a second place",
            }
        )
    return tuple(steps)


def build_result_component(
    result: ConversionResult,
    *,
    form: CurrentConversionForm,
    money_context: MoneyContext | None = None,
) -> dict[str, object]:
    base_currency = form.currency_for_code(result.quote.base_currency)
    quote_currency = form.currency_for_code(result.quote.quote_currency)
    base_minor_units = base_currency.minor_units if base_currency else 2
    quote_minor_units = quote_currency.minor_units if quote_currency else 2

    same_currency = result.quote.base_currency == result.quote.quote_currency
    historical = result.quote.historical
    used_previous = result.quote.used_previous_observation
    periodic_historical = historical and result.quote.observation_granularity in {
        ObservationGranularity.MONTHLY,
        ObservationGranularity.QUARTERLY,
    }
    provider_keys = ", ".join(key.upper() for key in result.quote.provider_keys)
    if same_currency:
        provider = "Exact same-currency rate"
        data_class = "Historical exact 1:1" if historical else "Exact 1:1"
        explanation = (
            "The currencies are identical, so no external historical observation is required."
            if historical
            else "The currencies are identical, so no external rate request is required."
        )
    else:
        provider = "Frankfurter"
        if provider_keys:
            provider = f"{provider} · {provider_keys}"
        if historical:
            if periodic_historical:
                period_label = result.quote.observation_granularity.value.capitalize()
                data_class = f"{period_label} historical observation"
                explanation = (
                    f"The selected provider publishes {period_label.lower()} observations. "
                    "This rate stands for its published period and is not presented as daily precision."
                )
            else:
                data_class = (
                    "Previous available observation" if used_previous else "Historical reference"
                )
                explanation = (
                    "The selected date had no accepted exact observation, so the nearest published "
                    "observation on or before it was used within the seven-day policy."
                    if used_previous
                    else "Historical reference exchange-rate data for the selected date."
                )
        else:
            data_class = "Cached reference" if result.stale else "Reference rate"
            explanation = (
                "A cached reference quote is being used because a fresh provider response is "
                "temporarily unavailable."
                if result.stale
                else "Reference exchange-rate data is informational; payment providers may use "
                "different rates or add fees."
            )

    requested_date = (
        date_format(result.quote.requested_date, "j M Y")
        if result.quote.requested_date is not None
        else None
    )
    effective_date = (
        date_format(result.quote.effective_date, "j M Y")
        if historical or not same_currency
        else None
    )
    fetched_at = None if same_currency else result.quote.fetched_at.strftime("%d %b %Y · %H:%M UTC")
    input_text = _grouped_money_text(result.input_amount, minor_units=base_minor_units)
    output_text = _grouped_money_text(result.output_amount, minor_units=quote_minor_units)
    rate_text = _decimal_text(result.quote.rate)

    source_country_code = _selected_value(form, "source_country")
    destination_country_code = _selected_value(form, "destination_country")
    source_country = form.country_for_code(source_country_code)
    destination_country = form.country_for_code(destination_country_code)

    story_date = (
        result.quote.requested_date
        if historical and result.quote.requested_date is not None
        else timezone.localdate()
    )
    story_params = {
        "source_country": source_country_code,
        "source_currency": result.quote.base_currency,
        "destination_country": destination_country_code,
        "destination_currency": result.quote.quote_currency,
        "selected_date": story_date.isoformat(),
        "historical": "1" if historical else "0",
    }
    current_context_params = {
        "country": destination_country_code,
        "currency": result.quote.quote_currency,
        "amount": format(result.output_amount, "f"),
    }

    trusted_snapshot_token = (
        build_trusted_conversion_snapshot_token(result) if not same_currency else None
    )
    share_token = build_conversion_share_token(result)
    share_href = f"{reverse('share_conversion_card')}?{urlencode({'snapshot': share_token})}"
    payment_estimate_form = (
        PaymentEstimateForm(
            source_currency_code=result.quote.base_currency,
            destination_currency_code=result.quote.quote_currency,
            source_minor_units=base_minor_units,
            destination_minor_units=quote_minor_units,
        )
        if not historical and not same_currency
        else None
    )
    trip_save = (
        {
            "token": build_budget_context_snapshot_token(money_context),
            "destination_name": (
                destination_country.name if destination_country else destination_country_code
            ),
        }
        if money_context is not None
        and not historical
        and bool(money_context.destination_country_code)
        else None
    )
    budget_interpretation = (
        build_budget_component(
            money_context,
            destination_minor_units=quote_minor_units,
        )
        if money_context is not None
        and not historical
        and bool(money_context.destination_country_code)
        else None
    )
    destination_city_slug = str(form.cleaned_data.get("destination_city_slug") or "")
    comparison_available = False
    if not historical and destination_country_code:
        try:
            comparison_available = comparison_destination_handoff_supported(
                destination_country_code, destination_city_slug
            )
        except DatabaseError:
            # Optional next-step discovery must never invalidate a valid FX result.
            comparison_available = False
    next_steps = _current_result_next_steps(
        result,
        destination_country_code=destination_country_code,
        destination_city_slug=destination_city_slug,
        comparison_available=comparison_available,
        payment_available=payment_estimate_form is not None,
        budget_available=budget_interpretation is not None,
    )
    decision_cards = _build_decision_cards(
        result,
        money_context=money_context,
        payment_available=payment_estimate_form is not None,
        budget_available=budget_interpretation is not None,
    )
    smart_summary = build_smart_result_summary(result, money_context=money_context)
    supporting_insights = build_supporting_money_insights(
        result,
        money_context=money_context,
        primary_kind=smart_summary.kind,
    )

    return {
        "id": "current-conversion-result",
        "input_amount": input_text,
        "input_currency": result.quote.base_currency,
        "output_amount": output_text,
        "output_currency": result.quote.quote_currency,
        "exact": same_currency,
        "stale": result.stale,
        "historical": historical,
        "smart_summary": smart_summary,
        "supporting_insights": supporting_insights,
        "decision_cards": decision_cards,
        "trip_save": trip_save,
        "next_steps": next_steps,
        "local_state": {
            "input_amount": format(result.input_amount, "f"),
            "output_amount": format(result.output_amount, "f"),
            "source_currency": result.quote.base_currency,
            "destination_currency": result.quote.quote_currency,
            "source_country": source_country_code,
            "source_country_name": source_country.name if source_country else "",
            "destination_country": destination_country_code,
            "destination_country_name": destination_country.name if destination_country else "",
            "rate_mode": "historical" if historical else "latest",
            "requested_date": (
                result.quote.requested_date.isoformat()
                if result.quote.requested_date is not None
                else ""
            ),
            "effective_date": result.quote.effective_date.isoformat(),
        },
        "share_conversion": {
            "href": share_href,
            "label": "Share conversion",
        },
        "time_machine": conversion_time_link(
            country_code=source_country_code,
            currency_code=result.quote.base_currency,
            amount=result.input_amount,
            year=story_date.year if historical else None,
        ),
        "money_culture_story": {
            "href": f"{reverse('money_culture_story')}?{urlencode(story_params)}",
            "historical": historical,
        },
        "current_destination_context": (
            {
                "href": (
                    f"{reverse('current_destination_context')}?{urlencode(current_context_params)}"
                ),
                "country_name": (
                    destination_country.name if destination_country else destination_country_code
                ),
                "currency_code": result.quote.quote_currency,
            }
            if historical and destination_country_code
            else None
        ),
        "ai_explanation": (
            {
                "token": trusted_snapshot_token,
                "label": "Optional AI explanation",
                "prompts": tuple(
                    {
                        "id": spec.intent.value,
                        "label": spec.label,
                        "question": spec.question,
                    }
                    for spec in available_explanation_intents(
                        historical=historical,
                        stale=result.stale,
                    )
                ),
            }
            if settings.AI_RUNTIME_EXPLANATION_ENABLED and not same_currency
            else None
        ),
        "destination_context_state": (
            money_context.destination_state.value if money_context is not None else ""
        ),
        "budget_interpretation": budget_interpretation,
        "payment_estimate": (
            {
                "token": trusted_snapshot_token,
                "budget_context_token": (
                    budget_interpretation["token"] if budget_interpretation is not None else ""
                ),
                "form": payment_estimate_form,
                "source_currency": result.quote.base_currency,
                "destination_currency": result.quote.quote_currency,
                "reference_amount": output_text,
                "effective_date": effective_date,
                "provider": provider,
                "stale": result.stale,
            }
            if payment_estimate_form is not None
            else None
        ),
        "historical_trend": (
            {
                "base_currency": result.quote.base_currency,
                "quote_currency": result.quote.quote_currency,
                "amount": format(result.input_amount, "f"),
                "selected_date_iso": result.quote.effective_date.isoformat(),
                "requested_date_iso": (
                    result.quote.requested_date.isoformat()
                    if result.quote.requested_date is not None
                    else result.quote.effective_date.isoformat()
                ),
            }
            if historical and not same_currency
            else None
        ),
        "status": (
            {"kind": "historical", "label": "Historical exact 1:1"}
            if historical and same_currency
            else (
                {
                    "kind": "historical-period",
                    "label": (
                        f"{result.quote.observation_granularity.value.capitalize()} "
                        "historical observation"
                    ),
                }
                if periodic_historical
                else (
                    {
                        "kind": "historical-previous" if used_previous else "historical",
                        "label": (
                            "Previous available observation"
                            if used_previous
                            else "Historical reference"
                        ),
                    }
                    if historical
                    else (
                        {"kind": "exact", "label": "Exact 1:1"}
                        if same_currency
                        else {
                            "kind": "cached" if result.stale else "reference",
                            "label": "Cached reference" if result.stale else "Reference rate",
                        }
                    )
                )
            )
        ),
        "rate_meta": {
            "rate_line": (
                f"1 {result.quote.base_currency} = {rate_text} {result.quote.quote_currency}"
            ),
            "data_class": data_class,
            "requested_date": requested_date,
            "effective_date": effective_date,
            "effective_date_label": "Observation date" if historical else "Effective date",
            "observation_frequency": (
                result.quote.observation_granularity.value.capitalize()
                if periodic_historical
                else None
            ),
            "provider": provider,
            "fetched_at": fetched_at,
            "explanation": explanation,
        },
        "announcement": (
            (
                f"{input_text} {result.quote.base_currency} remains "
                f"{output_text} {result.quote.quote_currency}. "
                + (
                    f"Historical identity conversion for {requested_date}."
                    if historical
                    else "No exchange-rate lookup was required."
                )
            )
            if same_currency
            else (
                f"{input_text} {result.quote.base_currency} is approximately "
                f"{output_text} {result.quote.quote_currency}. "
                + (
                    (
                        f"{result.quote.observation_granularity.value.capitalize()} historical "
                        f"observation effective {effective_date}."
                    )
                    if periodic_historical
                    else (
                        (
                            f"Requested {requested_date}; previous available observation "
                            f"{effective_date}."
                        )
                        if used_previous
                        else (
                            f"Historical observation {effective_date}."
                            if historical
                            else f"Reference rate effective {effective_date}."
                        )
                    )
                )
            )
        ),
    }


def _build_error_summary(form: CurrentConversionForm) -> list[dict[str, str]]:
    if len(form.errors) < 2:
        return []

    summary: list[dict[str, str]] = []
    for field_name, errors in form.errors.items():
        if not errors:
            continue
        if field_name == "__all__":
            summary.append(
                {
                    "href": "#current-conversion-form",
                    "label": "Conversion",
                    "message": str(errors[0]),
                }
            )
            continue

        bound_field = form[field_name]
        summary.append(
            {
                "href": f"#{bound_field.id_for_label}",
                "label": bound_field.label,
                "message": str(errors[0]),
            }
        )
    return summary


def build_converter_context(
    form: CurrentConversionForm,
    *,
    result: ConversionResult | None = None,
    conversion_error: dict[str, str] | None = None,
    validation_attempted: bool = False,
    conversion_active: bool = False,
    preserve_previous_result: bool = False,
    historical_currency_suggestions: list[tuple[str, object]] | None = None,
    destination_context_component: dict[str, object] | None = None,
    money_context: MoneyContext | None = None,
) -> dict[str, object]:
    return {
        "form": form,
        "country_scenes": build_country_scene_map(),
        "daily_trip": daily_trip_component(timezone.localdate()),
        "source": _selection_context(form, "source"),
        "destination": _selection_context(form, "destination"),
        "result_component": (
            build_result_component(result, form=form, money_context=money_context)
            if result
            else None
        ),
        "conversion_error": conversion_error,
        "error_summary": _build_error_summary(form) if validation_attempted else [],
        "has_result": result is not None,
        "conversion_active": conversion_active or result is not None,
        "preserve_previous_result": preserve_previous_result,
        "historical_currency_suggestions": historical_currency_suggestions or [],
        "destination_context_component": destination_context_component,
        "reference_data_ready": form.reference_data_ready,
    }
