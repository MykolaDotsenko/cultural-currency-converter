from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.common.data_text import local_text
from apps.common.number_text import group_thousands, shorten_rate
from apps.common.rate_sources import rate_sources_text
from apps.common.result_link import result_url
from apps.countries.scene_presentation import place_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.models import TypicalPriceCategory
from apps.culture.presentation import build_destination_context_component
from apps.culture.price_list import confidence_text, source_quality_text
from apps.culture.services import DestinationContext, TypicalPriceContext
from apps.exchange.ai.contextual import (
    COMPARISON_AI_CAPABILITY,
    ComparisonExplanationIntent,
    available_comparison_explanation_intents,
    build_comparison_explanation_packet,
)
from apps.exchange.ai.packet_tokens import GroundedPacketTokenError, build_grounded_packet_token
from apps.exchange.budget import BudgetAssumptions, BudgetInterpretationState, BudgetScope
from apps.exchange.budget_presentation import budget_band_label
from apps.exchange.comparison import DestinationComparison, DestinationComparisonSide
from apps.exchange.enough_presentation import level_text
from apps.exchange.everyday_value import build_side_by_side_rows


def _money_text(value: Decimal, *, minor_units: int) -> str:
    return group_thousands(f"{value:.{minor_units}f}")


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _category_label(value: str) -> str:
    try:
        return str(TypicalPriceCategory(value).label)
    except ValueError:
        return value.replace("_", " ").capitalize()


def _whole_or_money_text(value: Decimal, *, minor_units: int) -> str:
    return _money_text(value, minor_units=0 if value == value.to_integral_value() else minor_units)


def _range_text(low: Decimal, high: Decimal, *, minor_units: int) -> str:
    text = _money_text(low, minor_units=minor_units)
    return text if high == low else f"{text}\u2013{_money_text(high, minor_units=minor_units)}"


def _day_rows(
    side: DestinationComparisonSide,
    assumptions: BudgetAssumptions,
    context: DestinationContext | None,
    *,
    minor_units: int,
) -> tuple[dict[str, object], ...]:
    """Every purchase of the day with what we know about it, so nothing seems missing by mistake."""

    lines = {line.category: line for line in side.budget.lines}
    city_prices: dict[str, TypicalPriceContext] = {}
    if context is not None and not side.destination_city_slug:
        for price in context.prices:
            if price.city_slug:
                city_prices.setdefault(price.category, price)

    rows = []
    for item in assumptions.categories:
        units = item.units_per_person_per_day
        line, city_price = lines.get(item.category), city_prices.get(item.category)
        amount = note = ""
        if line is not None:
            amount = _range_text(
                line.per_person_daily_low, line.per_person_daily_high, minor_units=minor_units
            )
            if side.destination_city_slug and line.scope is BudgetScope.NATIONAL:
                note = _("price for the whole country")
        elif city_price is not None:
            # Shown, because the page names this price above. Never added to a country's day.
            low, high = city_price.amount_low, city_price.amount_high or city_price.amount_low
            amount = _range_text(low * units, high * units, minor_units=minor_units)
            note = _("%(city)s only") % {"city": local_name(city_price.city)}
        rows.append(
            {
                "label": _category_label(item.category),
                "units": _decimal_text(units),
                "amount": amount,
                "note": note,
                "city_only": line is None and city_price is not None,
            }
        )
    return tuple(rows)


def _place_name(side: DestinationComparisonSide, destination_name: str) -> str:
    """ "Delhi" instead of "Delhi, India": a sentence needs a form that only one name has."""

    if side.destination_city_slug:
        return destination_name.partition(", ")[0]
    return destination_name


def _price_components(context: DestinationContext | None) -> list[dict[str, object]]:
    if context is None:
        return []
    return build_destination_context_component(context, historical=False)["prices"]


def _provider_label(side: DestinationComparisonSide) -> str:
    quote = side.conversion.quote
    if quote.base_currency == quote.quote_currency:
        return _("Same currency, no exchange needed")
    return rate_sources_text(quote.provider_keys) or _("Source not named")


def _destination_token(side: DestinationComparisonSide) -> str:
    return (
        f"{side.destination_country_code}:{side.destination_city_slug}"
        if side.destination_city_slug
        else side.destination_country_code
    )


def _side_action_urls(side: DestinationComparisonSide) -> dict[str, str]:
    token = _destination_token(side)
    quote = side.conversion.quote
    converter_params = {
        "convert": "1",
        "amount": format(side.conversion.input_amount, "f"),
        "source_currency": quote.base_currency,
        "destination_country": side.destination_country_code,
        "destination_currency": side.currency_code,
        "rate_mode": "latest",
    }
    if side.destination_city_slug:
        converter_params["destination_city_slug"] = side.destination_city_slug

    city_profile_url = ""
    if side.destination_city_slug and side.city_profile_available:
        city_profile_url = reverse(
            "city_money_profile",
            kwargs={
                "country_code": side.destination_country_code,
                "city_slug": side.destination_city_slug,
            },
        )

    return {
        "converter_url": result_url(converter_params),
        "budget_url": (f"{reverse('destination_mode')}?{urlencode({'destination': token})}"),
        "city_profile_url": city_profile_url,
    }


def _side_component(
    side: DestinationComparisonSide,
    *,
    assumptions: BudgetAssumptions,
    context: DestinationContext | None,
    destination_name: str,
    minor_units: int,
) -> dict[str, object]:
    budget = side.budget
    payment = side.payment_guidance

    actions = _side_action_urls(side)
    day_rows = _day_rows(side, assumptions, context, minor_units=minor_units)

    return {
        "destination_name": destination_name,
        "place_name": _place_name(side, destination_name),
        "destination_country_code": side.destination_country_code,
        "destination_city_slug": side.destination_city_slug,
        "theme": country_theme_key(side.destination_country_code),
        "scene": place_scene_component(side.destination_country_code, side.destination_city_slug),
        "currency_code": side.currency_code,
        "converted_amount": _money_text(side.converted_amount, minor_units=minor_units),
        "rate": shorten_rate(side.conversion.quote.rate),
        "effective_date": date_format(side.conversion.quote.effective_date, "SHORT_DATE_FORMAT"),
        "providers": _provider_label(side),
        "stale": side.conversion.stale,
        "context_state": side.destination_state.value,
        "context_as_of": date_format(side.context_as_of, "SHORT_DATE_FORMAT"),
        **actions,
        "budget": {
            "complete": budget.state is BudgetInterpretationState.COMPLETE,
            "level": budget.level.value if budget.level else "",
            "level_word": level_text(budget.level),
            "band_label": budget_band_label(budget.band),
            "daily_budget_per_person": _money_text(
                budget.daily_budget_per_person,
                minor_units=minor_units,
            ),
            "daily_total": _range_text(
                sum((line.per_person_daily_low for line in budget.lines), Decimal(0)),
                sum((line.per_person_daily_high for line in budget.lines), Decimal(0)),
                minor_units=minor_units,
            ),
            "rows": day_rows,
            "any_price": any(row["amount"] for row in day_rows),
            "has_city_price": any(row["city_only"] for row in day_rows),
            "missing_categories": tuple(
                _category_label(category) for category in budget.missing_categories
            ),
            "lines": tuple(
                {
                    "category": line.category,
                    "label": line.label,
                    "scope_label": line.scope_label,
                    "scope_kind": line.scope.value,
                    "scope_badge": (
                        _("City price") if line.scope.value == "city" else _("Whole country")
                    ),
                    "scope_is_fallback": bool(
                        side.destination_city_slug and line.scope.value == "national"
                    ),
                    "units": _decimal_text(line.units_per_person_per_day),
                    "amount": _range_text(
                        line.per_person_daily_low,
                        line.per_person_daily_high,
                        minor_units=minor_units,
                    ),
                    "observed_at": date_format(line.observed_at, "SHORT_DATE_FORMAT"),
                    "confidence": confidence_text(line.confidence),
                    "source_class": capfirst(source_quality_text(line.source_class)),
                    "source_name": line.source_name,
                    "source_url": line.source_url,
                }
                for line in budget.lines
            ),
        },
        "payment": (
            {
                "summary": local_text(payment.summary),
                "payment_customs": local_text(payment.payment_customs),
                "cash_usage": local_text(payment.cash_usage),
                "atm_notes": local_text(payment.atm_notes),
                "tipping": local_text(payment.tipping),
                "dcc_warning": local_text(payment.dcc_warning),
                "source_name": payment.source_name,
                "source_url": payment.source_url,
                "verified_at": date_format(payment.verified_at, "SHORT_DATE_FORMAT"),
            }
            if payment is not None
            else None
        ),
    }


def build_destination_comparison_component(
    comparison: DestinationComparison,
    *,
    left_destination_name: str,
    right_destination_name: str,
    source_minor_units: int,
    left_minor_units: int,
    right_minor_units: int,
    left_context: DestinationContext | None = None,
    right_context: DestinationContext | None = None,
    ai_locale: str = "en",
    ai_focus_instruction_suffix: str = "",
) -> dict[str, object]:
    """Build one descriptive, non-ranking presentation contract."""

    ai_explanation = None
    if settings.AI_RUNTIME_EXPLANATION_ENABLED:
        try:
            prompts = []
            for spec in available_comparison_explanation_intents():
                packet = build_comparison_explanation_packet(
                    comparison,
                    left_destination_name=left_destination_name,
                    right_destination_name=right_destination_name,
                    intent=ComparisonExplanationIntent(spec.intent_id),
                    locale=ai_locale,
                    focus_instruction_suffix=ai_focus_instruction_suffix,
                )
                prompts.append(
                    {
                        "id": spec.intent_id,
                        "label": str(spec.label),
                        "question": spec.question,
                        "token": build_grounded_packet_token(
                            packet,
                            capability=COMPARISON_AI_CAPABILITY,
                        ),
                    }
                )
        except GroundedPacketTokenError:
            prompts = []
        if prompts:
            ai_explanation = {"prompts": tuple(prompts)}

    return {
        "source_amount": _whole_or_money_text(
            comparison.source_amount,
            minor_units=source_minor_units,
        ),
        "source_currency_code": comparison.source_currency_code,
        "duration_days": comparison.assumptions.duration_days,
        "travelers": comparison.assumptions.travelers,
        "coverage_complete": comparison.coverage_complete,
        "everyday_rows": build_side_by_side_rows(
            _price_components(left_context),
            _price_components(right_context),
        ),
        "selected_categories": tuple(
            {
                "label": _category_label(item.category),
                "units": _decimal_text(item.units_per_person_per_day),
            }
            for item in comparison.assumptions.categories
        ),
        "shared_categories": tuple(
            _category_label(category) for category in comparison.shared_categories
        ),
        "left": _side_component(
            comparison.left,
            assumptions=comparison.assumptions,
            context=left_context,
            destination_name=left_destination_name,
            minor_units=left_minor_units,
        ),
        "right": _side_component(
            comparison.right,
            assumptions=comparison.assumptions,
            context=right_context,
            destination_name=right_destination_name,
            minor_units=right_minor_units,
        ),
        "ai_explanation": ai_explanation,
    }
