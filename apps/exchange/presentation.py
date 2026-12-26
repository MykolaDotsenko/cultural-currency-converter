from __future__ import annotations

import logging
from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.data_text import local_text
from apps.common.dates import moment_text
from apps.common.number_text import group_thousands, lost_in_rounding, shorten_rate
from apps.countries.scene_presentation import (
    build_country_scene_map,
    country_scene_component,
    landmarks_of_the_day,
)
from apps.countries.theme_profiles import (
    country_theme_key,
    country_theme_profile,
    currency_theme_key,
)
from apps.culture.currency_stories import CurrencyStories, currency_stories
from apps.culture.daily_riddle import riddle_of
from apps.culture.daily_riddle_presentation import riddle_question
from apps.culture.time_machine_presentation import (
    birth_year_component,
    conversion_time_link,
)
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
from apps.exchange.period_text import period_text
from apps.exchange.result_summary import build_paying_tips, build_smart_result_summary
from apps.exchange.share_snapshot import build_conversion_share_token
from apps.exchange.trusted_snapshot import build_trusted_conversion_snapshot_token

logger = logging.getLogger("cultural_currency.culture")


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
        "country_name": country.name if country else _("Any country"),
        "currency_code": currency.code if currency else currency_code,
        "currency_name": currency.name if currency else _("Choose currency"),
        "theme": country_theme_key(country.iso2) if country else currency_theme_key(currency_code),
        "scene": country_scene_component(country.iso2) if country else None,
        "atmosphere": local_text(theme_profile.atmosphere) if theme_profile else "",
        "editorial_cue": (
            local_text(theme_profile.editorial_cues[0])
            if theme_profile is not None and theme_profile.editorial_cues
            else ""
        ),
    }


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
                "label": _("Add my card or ATM fees"),
                "href": "#payment-estimate-region",
            }
        )
    if budget_available:
        steps.append(
            {
                "kind": "budget",
                "label": _("Plan a daily budget"),
                "href": "#budget-interpretation-region",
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
                "label": _("Compare with another place"),
                "href": f"{reverse('destination_comparison')}?{urlencode(params)}",
            }
        )
    steps.append(
        {
            "kind": "shopping",
            "label": _("Work out an online purchase"),
            "href": reverse("shopping_calculation"),
        }
    )
    return tuple(steps)


def build_result_component(
    result: ConversionResult,
    *,
    form: CurrentConversionForm,
    money_context: MoneyContext | None = None,
    planning_context: MoneyContext | None = None,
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
        provider = _("Exact same-currency rate")
        data_class = _("Historical exact 1:1") if historical else _("Exact 1:1")
        explanation = (
            _("Both sides use the same currency, so nothing is converted.")
            if historical
            else _("The currencies are identical, so no external rate request is required.")
        )
    else:
        provider = _("Frankfurter")
        if provider_keys:
            provider = f"{provider} · {provider_keys}"
        if historical:
            if periodic_historical:
                period_label = period_text(result.quote.observation_granularity)
                data_class = _("%(period_label)s rate from the past") % {
                    "period_label": period_label
                }
                explanation = _(
                    "This source publishes %(lower)s rates. This one stands for the whole"
                    " period, not for one day."
                ) % {"lower": period_label.lower()}
            else:
                data_class = (
                    _("Nearest earlier rate") if used_previous else _("Historical reference")
                )
                explanation = (
                    _(
                        "No rate was published on that day, so this is the nearest one before"
                        " it, at most seven days earlier."
                    )
                    if used_previous
                    else _(
                        "This was the reference rate on that day. Banks and cards may have "
                        "used another."
                    )
                )
        else:
            data_class = _("Last saved rate") if result.stale else _("Reference rate")
            explanation = (
                _("The newest rate could not be loaded, so this is the last one we saved.")
                if result.stale
                else _(
                    "This is a reference rate. Your bank, card or cash machine may use another "
                    "rate or add fees."
                )
            )

    requested_date = (
        date_format(result.quote.requested_date, "SHORT_DATE_FORMAT")
        if result.quote.requested_date not in {None, result.quote.effective_date}
        else None
    )
    effective_date = (
        date_format(result.quote.effective_date, "SHORT_DATE_FORMAT")
        if historical or not same_currency
        else None
    )
    fetched_at = None if same_currency else moment_text(result.quote.fetched_at)
    input_text = _grouped_money_text(result.input_amount, minor_units=base_minor_units)
    output_text = _grouped_money_text(result.output_amount, minor_units=quote_minor_units)
    smallest = lost_in_rounding(result.input_amount, result.output_amount)
    if smallest:
        output_text = f"< {smallest}"
    exact_rate = _decimal_text(result.quote.rate)
    rate_text = shorten_rate(result.quote.rate)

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
            planning_context or money_context,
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
    return {
        "id": "current-conversion-result",
        "input_amount": input_text,
        "input_currency": result.quote.base_currency,
        "output_amount": output_text,
        "smallest_sum": smallest,
        "output_currency": result.quote.quote_currency,
        "exact": same_currency,
        "stale": result.stale,
        "historical": historical,
        "destination_city_name": (
            money_context.destination_context.city_name
            if money_context is not None and money_context.destination_context is not None
            else ""
        ),
        "smart_summary": build_smart_result_summary(result),
        "paying_tips": build_paying_tips(result, money_context=money_context),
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
            "label": _("Share conversion"),
        },
        "time_machine": conversion_time_link(
            country_code=source_country_code,
            currency_code=result.quote.base_currency,
            amount=result.input_amount,
            year=story_date.year if historical else None,
        ),
        "currency_story": _currency_story(result.quote.quote_currency),
        "money_culture_story": {
            "href": f"{reverse('money_culture_story')}?{urlencode(story_params)}",
            # Each half of the converter opens the money of its own country.
            **{
                f"{side}_href": (
                    f"{reverse('money_culture_story')}?"
                    + urlencode(
                        {
                            name: value
                            for name, value in story_params.items()
                            if name.startswith(side) or name in ("selected_date", "historical")
                        }
                    )
                )
                for side in ("source", "destination")
            },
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
                "label": _("Optional AI explanation"),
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
            # The chart draws daily rates; an old monthly one has none around it.
            if historical and not same_currency and not periodic_historical
            else None
        ),
        "status": (
            {"kind": "historical", "label": _("Historical exact 1:1")}
            if historical and same_currency
            else (
                {
                    "kind": "historical-period",
                    "label": (
                        _("%(capitalize)s rate from the past")
                        % {"capitalize": period_text(result.quote.observation_granularity)}
                    ),
                }
                if periodic_historical
                else (
                    {
                        "kind": "historical-previous" if used_previous else "historical",
                        "label": (
                            _("Nearest earlier rate")
                            if used_previous
                            else _("Historical reference")
                        ),
                    }
                    if historical
                    else (
                        {"kind": "exact", "label": _("Exact 1:1")}
                        if same_currency
                        else {
                            "kind": "cached" if result.stale else "reference",
                            "label": _("Last saved rate") if result.stale else _("Reference rate"),
                        }
                    )
                )
            )
        ),
        "rate_meta": {
            "rate_line": (
                f"1 {result.quote.base_currency} = {rate_text} {result.quote.quote_currency}"
            ),
            "exact_rate": exact_rate if exact_rate != rate_text else "",
            "data_class": data_class,
            "requested_date": requested_date,
            "effective_date": effective_date,
            "effective_date_label": _("Date of the rate") if historical else _("Rate date"),
            "observation_frequency": (
                period_text(result.quote.observation_granularity) if periodic_historical else None
            ),
            "provider": provider,
            "fetched_at": fetched_at,
            "explanation": explanation,
        },
        "announcement": (
            (
                (
                    _(
                        "%(input_text)s %(base_currency)s remains %(output_text)s %(quote_currency)s. "
                    )
                    % {
                        "input_text": input_text,
                        "base_currency": result.quote.base_currency,
                        "output_text": output_text,
                        "quote_currency": result.quote.quote_currency,
                    }
                )
                + (
                    _("The same currency on both sides, %(requested_date)s.")
                    % {"requested_date": requested_date or effective_date}
                    if historical
                    else _("No exchange-rate lookup was required.")
                )
            )
            if same_currency
            else (
                (
                    (
                        _(
                            "%(input_text)s %(base_currency)s is less than %(output_text)s "
                            "%(quote_currency)s. "
                        )
                        if smallest
                        else _(
                            "%(input_text)s %(base_currency)s is approximately %(output_text)s "
                            "%(quote_currency)s. "
                        )
                    )
                    % {
                        "input_text": input_text,
                        "base_currency": result.quote.base_currency,
                        "output_text": smallest or output_text,
                        "quote_currency": result.quote.quote_currency,
                    }
                )
                + (
                    (
                        _("%(capitalize)s rate from the past, %(effective_date)s.")
                        % {
                            "capitalize": period_text(result.quote.observation_granularity),
                            "effective_date": effective_date,
                        }
                    )
                    if periodic_historical
                    else (
                        (
                            _(
                                "You asked for %(requested_date)s. The nearest rate is from "
                                "%(effective_date)s."
                            )
                            % {"requested_date": requested_date, "effective_date": effective_date}
                        )
                        if used_previous
                        else (
                            _("The rate of %(effective_date)s.")
                            % {"effective_date": effective_date}
                            if historical
                            else _("Reference rate of %(effective_date)s.")
                            % {"effective_date": effective_date}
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
                    "label": _("Conversion"),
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


def _currency_story(code: str) -> CurrencyStories | None:
    """One story for the money received. It is optional, so its failure never costs the result."""

    try:
        stories = currency_stories((code,))[code]
    except DatabaseError:
        logger.warning("currency_story_unavailable", exc_info=True)
        return None
    return stories if stories.lead else None


def build_converter_context(
    form: CurrentConversionForm,
    *,
    result: ConversionResult | None = None,
    conversion_error: dict[str, object] | None = None,
    validation_attempted: bool = False,
    conversion_active: bool = False,
    preserve_previous_result: bool = False,
    historical_currency_suggestions: list[tuple[str, object]] | None = None,
    destination_context_component: dict[str, object] | None = None,
    money_context: MoneyContext | None = None,
    planning_context: MoneyContext | None = None,
) -> dict[str, object]:
    riddle = riddle_question(riddle_of(timezone.localdate()))
    return {
        "form": form,
        "country_scenes": build_country_scene_map(),
        "riddle": riddle,
        "birth_year": birth_year_component(
            _selected_value(form, "source_country"), seen=str(riddle["country_code"])
        ),
        "studio_scenes": landmarks_of_the_day(timezone.localdate(), 4),
        "source": _selection_context(form, "source"),
        "destination": _selection_context(form, "destination"),
        "result_component": (
            build_result_component(
                result,
                form=form,
                money_context=money_context,
                planning_context=planning_context,
            )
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
