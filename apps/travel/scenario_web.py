from __future__ import annotations

import logging
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, DecimalException, InvalidOperation, localcontext
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import DatabaseError, transaction
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.common.country_text import local_name, place_label
from apps.common.counts import starts_text
from apps.common.number_text import group_thousands
from apps.common.result_link import result_url
from apps.countries.models import City, Country, Currency
from apps.culture.presentation import build_destination_context_component
from apps.culture.price_list import category_name
from apps.culture.services import build_destination_context
from apps.culture.trip_in_year_presentation import trip_in_year_link
from apps.exchange.budget import BudgetAssumptions
from apps.exchange.budget_snapshot import (
    BudgetContextTokenError,
    TrustedBudgetContextSnapshot,
    load_budget_context_snapshot_token,
)
from apps.exchange.city_prices import priced_cities, resolve_city_token
from apps.exchange.config import FxConfigurationError
from apps.exchange.domain import FxDomainError
from apps.exchange.forms import BudgetInterpretationForm, parse_amount_text
from apps.exchange.payment_budget_snapshot import (
    PaymentBudgetHandoffTokenError,
    load_payment_budget_handoff_token,
)
from apps.exchange.payment_estimate import PaymentEstimateError, estimate_payment_value
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion
from apps.exchange.shopping import SHOPPING_UNKNOWN_COSTS, shopping_home_costs
from apps.exchange.shopping_snapshot import (
    ShoppingContextTokenError,
    load_shopping_context_snapshot_token,
)
from apps.exchange.web.gateways import build_latest_quote_gateway
from apps.measurement.counting import note, note_saved_plan
from apps.measurement.models import Event
from apps.travel.forms import SavedScenarioPlanningForm, SavedScenarioSpendForm
from apps.travel.models import (
    SavedScenario,
    SavedScenarioBudgetBasis,
    SavedScenarioKind,
    SavedScenarioObservation,
    SavedScenarioObservationKind,
    SavedScenarioSpendEntry,
    ScenarioNotificationCadence,
    ScenarioNotificationType,
)
from apps.travel.notification_preferences import notification_preferences_for_scenario
from apps.travel.notification_texts import REMINDER_TEXTS
from apps.travel.offline_snapshot import build_offline_snapshot_revision
from apps.travel.scenario_comparison import (
    ScenarioRateDirection,
    compare_scenario_observations,
)
from apps.travel.scenario_schedule import TripScheduleState, evaluate_trip_schedule
from apps.travel.scenarios import (
    SavedScenarioError,
    SavedScenarioSpec,
    create_saved_scenario,
    record_scenario_recheck,
    record_scenario_spend,
)
from apps.travel.share_snapshot import ScenarioShareTokenError, build_scenario_share_token
from apps.travel.trip_budget import (
    TripBudgetDayBasis,
    calculate_trip_budget_summary,
    resolve_trip_budget_reference,
)
from apps.travel.trip_holidays import build_trip_holidays

logger = logging.getLogger("cultural_currency.travel")


def _decimal_input_text(value) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _scenario_converter_url(scenario: SavedScenario) -> str:
    params = {
        "convert": "1",
        "amount": _decimal_input_text(scenario.source_amount),
        "source_currency": scenario.source_currency.code,
        "destination_currency": scenario.destination_currency.code,
    }
    if scenario.source_country is not None:
        params["source_country"] = scenario.source_country.iso2
    if scenario.destination_country is not None:
        params["destination_country"] = scenario.destination_country.iso2
    if scenario.destination_city is not None:
        params["destination_city_slug"] = scenario.destination_city.slug
    return result_url(params)


def _scenario_reopen_url(scenario: SavedScenario) -> str:
    if scenario.kind != SavedScenarioKind.SHOPPING:
        return _scenario_converter_url(scenario)

    try:
        shopping = scenario.shopping_assumptions
    except ObjectDoesNotExist:
        return reverse("shopping_calculation")

    params = {
        "purchase_country": scenario.source_country.iso2 if scenario.source_country else "",
        "purchase_currency": scenario.source_currency.code,
        "home_currency": scenario.destination_currency.code,
        "item_price": _decimal_input_text(shopping.item_price),
        "shipping": _decimal_input_text(shopping.shipping),
        "known_fees": _decimal_input_text(shopping.known_fees),
        "fx_markup_percent": _decimal_input_text(shopping.fx_markup_percent),
    }
    return f"{reverse('shopping_calculation')}?{urlencode(params)}"


def _signed_decimal_text(value: Decimal) -> str:
    text = _decimal_input_text(value)
    if value > 0:
        return f"+{text}"
    return text


def _scenario_rate_comparison_component(
    scenario: SavedScenario,
    *,
    initial_observation,
    latest_observation,
) -> dict[str, object] | None:
    if (
        initial_observation is None
        or latest_observation is None
        or initial_observation.pk == latest_observation.pk
    ):
        return None

    comparison = compare_scenario_observations(initial_observation, latest_observation)
    if comparison.direction is ScenarioRateDirection.HIGHER:
        difference_phrase = _("%(group_thousands)s %(code)s more") % {
            "group_thousands": group_thousands(
                _decimal_input_text(abs(comparison.output_amount_difference))
            ),
            "code": scenario.destination_currency.code,
        }
    elif comparison.direction is ScenarioRateDirection.LOWER:
        difference_phrase = _("%(group_thousands)s %(code)s less") % {
            "group_thousands": group_thousands(
                _decimal_input_text(abs(comparison.output_amount_difference))
            ),
            "code": scenario.destination_currency.code,
        }
    else:
        difference_phrase = _("the same amount")

    return {
        "difference_phrase": difference_phrase,
        "rate_change_percent": _signed_decimal_text(comparison.rate_difference_percent),
        "initial_output": _decimal_input_text(initial_observation.output_amount),
        "latest_output": _decimal_input_text(latest_observation.output_amount),
        "initial_effective_date": initial_observation.effective_date,
        "latest_effective_date": latest_observation.effective_date,
        "changed": comparison.changed,
    }


def _scenario_schedule_component(
    scenario: SavedScenario,
    *,
    as_of: date,
) -> dict[str, object] | None:
    try:
        schedule = evaluate_trip_schedule(
            start_date=scenario.travel_start_date,
            end_date=scenario.travel_end_date,
            as_of=as_of,
        )
    except ValueError:
        logger.warning(
            "saved_scenario_schedule_invalid",
            extra={"scenario_id": scenario.pk},
        )
        return None

    if schedule.state is TripScheduleState.UNSCHEDULED:
        return None

    if schedule.state is TripScheduleState.UPCOMING:
        days = schedule.days_until_start or 0
        headline = starts_text(days)
    elif schedule.state is TripScheduleState.ACTIVE:
        headline = _("Your trip is on")
    elif schedule.state is TripScheduleState.STARTED:
        headline = _("Your trip has started")
    else:
        headline = _("This trip has ended")

    return {
        "state": schedule.state,
        "headline": headline,
        "start_date": schedule.start_date,
        "end_date": schedule.end_date,
        "days_until_start": schedule.days_until_start,
        "days_since_end": schedule.days_since_end,
    }


def _format_currency_amount(value: Decimal, *, minor_units: int) -> str:
    if not 0 <= minor_units <= 6:
        raise ValueError("Currency minor units must be between 0 and 6.")

    quantum = Decimal(1).scaleb(-minor_units)
    try:
        with localcontext() as context:
            context.prec = max(64, len(value.as_tuple().digits) + minor_units + 8)
            rounded = value.quantize(quantum, rounding=ROUND_HALF_EVEN)
    except InvalidOperation as exc:
        raise ValueError("Currency amount cannot be represented for display.") from exc
    return format(rounded, f".{minor_units}f") if minor_units else format(rounded, "f")


def _scenario_shopping_component(
    scenario: SavedScenario,
    *,
    initial_observation,
) -> dict[str, object] | None:
    if scenario.kind != SavedScenarioKind.SHOPPING or initial_observation is None:
        return None

    try:
        shopping = scenario.shopping_assumptions
    except ObjectDoesNotExist:
        logger.warning(
            "saved_shopping_scenario_payload_missing",
            extra={"scenario_id": scenario.pk},
        )
        return None

    try:
        reference, estimated, markup_cost = shopping_home_costs(
            reference_home_cost=initial_observation.output_amount,
            fx_markup_percent=shopping.fx_markup_percent,
            home_minor_units=scenario.destination_currency.minor_units,
        )
    except ValueError:
        logger.warning(
            "saved_shopping_scenario_payload_invalid",
            extra={"scenario_id": scenario.pk},
        )
        return None

    source_minor_units = scenario.source_currency.minor_units
    destination_minor_units = scenario.destination_currency.minor_units
    return {
        "item_price": _format_currency_amount(
            shopping.item_price,
            minor_units=source_minor_units,
        ),
        "shipping": _format_currency_amount(
            shopping.shipping,
            minor_units=source_minor_units,
        ),
        "known_fees": _format_currency_amount(
            shopping.known_fees,
            minor_units=source_minor_units,
        ),
        "purchase_total": _format_currency_amount(
            scenario.source_amount,
            minor_units=source_minor_units,
        ),
        "fx_markup_percent": _decimal_input_text(shopping.fx_markup_percent),
        "reference_home_cost": _format_currency_amount(
            reference,
            minor_units=destination_minor_units,
        ),
        "estimated_home_cost": _format_currency_amount(
            estimated,
            minor_units=destination_minor_units,
        ),
        "fx_markup_cost": _format_currency_amount(
            markup_cost,
            minor_units=destination_minor_units,
        ),
        "unknown_costs": SHOPPING_UNKNOWN_COSTS,
    }


def _scenario_trip_budget_component(
    scenario: SavedScenario,
    *,
    initial_observation,
    spend_entries: tuple[SavedScenarioSpendEntry, ...],
    as_of: date,
) -> dict[str, object] | None:
    if scenario.kind != SavedScenarioKind.BUDGET or initial_observation is None:
        return None

    with localcontext() as context:
        context.prec = 64
        confirmed_spend = sum((entry.amount for entry in spend_entries), Decimal("0"))
    try:
        reference_budget = resolve_trip_budget_reference(
            budget_basis=scenario.budget_basis,
            initial_destination_amount=initial_observation.output_amount,
            planning_destination_amount=scenario.planning_destination_amount,
        )
        summary = calculate_trip_budget_summary(
            reference_budget=reference_budget,
            confirmed_spend=confirmed_spend,
            duration_days=scenario.duration_days,
            travel_start_date=scenario.travel_start_date,
            travel_end_date=scenario.travel_end_date,
            as_of=as_of,
        )
    except ValueError:
        logger.warning(
            "saved_scenario_trip_budget_invalid",
            extra={"scenario_id": scenario.pk},
        )
        return None

    minor_units = scenario.destination_currency.minor_units
    day_label = ""
    if summary.day_basis is TripBudgetDayBasis.SCHEDULE:
        if scenario.travel_start_date is not None and as_of < scenario.travel_start_date:
            day_label = _("per day")
        else:
            day_label = _("per day left")
    elif summary.day_basis is TripBudgetDayBasis.PLAN:
        day_label = _("per day")

    return {
        "reference_budget": _format_currency_amount(
            summary.reference_budget,
            minor_units=minor_units,
        ),
        "confirmed_spend": _format_currency_amount(
            summary.confirmed_spend,
            minor_units=minor_units,
        ),
        "remaining": _format_currency_amount(
            summary.remaining,
            minor_units=minor_units,
        ),
        "over_reference": _format_currency_amount(
            summary.over_reference,
            minor_units=minor_units,
        ),
        "is_over_reference": summary.is_over_reference,
        "days": summary.days,
        "day_label": day_label,
        "has_remaining_per_day": summary.remaining_per_day is not None,
        "remaining_per_day": (
            _format_currency_amount(
                summary.remaining_per_day,
                minor_units=minor_units,
            )
            if summary.remaining_per_day is not None
            else None
        ),
    }


def _scenario_local_context(
    scenario: SavedScenario,
    *,
    observation,
    as_of: date,
) -> dict[str, object]:
    """Build current reviewed destination context only after explicit user request."""

    if (
        scenario.kind not in (SavedScenarioKind.TRIP, SavedScenarioKind.BUDGET)
        or scenario.destination_country is None
        or observation is None
    ):
        return {
            "state": "empty",
            "component": None,
            "message": (_("Local prices need a trip with a place and a saved exchange rate.")),
        }

    try:
        context = build_destination_context(
            country_code=scenario.destination_country.iso2,
            converted_amount=observation.output_amount,
            quote_currency=scenario.destination_currency.code,
            as_of=as_of,
            price_limit=3,
            city_slug=(
                scenario.destination_city.slug if scenario.destination_city is not None else ""
            ),
        )
    except (DatabaseError, DecimalException, ValueError) as exc:
        logger.warning(
            "saved_scenario_local_context_unavailable",
            extra={
                "scenario_id": scenario.pk,
                "error_code": exc.__class__.__name__,
            },
        )
        return {
            "state": "degraded",
            "component": None,
            "message": (
                _("Try again a little later. Your trip and its saved rate were not changed.")
            ),
        }

    trip_holidays = None
    try:
        trip_holidays = build_trip_holidays(scenario, as_of=as_of)
    except (DatabaseError, ValueError) as exc:
        # Calendar is optional; a failed look-up must not invalidate the
        # previously reviewed context or mutate the stored FX observation.
        logger.warning(
            "saved_trip_calendar_review_unavailable",
            extra={"error_code": exc.__class__.__name__},
        )

    # A reviewed holiday in the actual trip window may be the only published
    # destination evidence. Never discard it merely because today's Money
    # Context has no price, payment or near-term calendar coverage.
    has_current_context = context is not None and context.has_content
    if not has_current_context and trip_holidays is None:
        return {
            "state": "empty",
            "component": None,
            "message": (
                _("We show prices only when we have checked them, so nothing is listed for now.")
            ),
        }

    return {
        "state": "available",
        "component": (
            build_destination_context_component(
                context,
                historical=False,
                show_explore_nav=False,
            )
            if has_current_context
            else None
        ),
        "message": "",
        "trip_holidays": trip_holidays,
        "amount": _format_currency_amount(
            observation.output_amount,
            minor_units=scenario.destination_currency.minor_units,
        ),
        "currency": scenario.destination_currency.code,
        "observation_effective_date": observation.effective_date,
        "as_of": as_of,
    }


def _before_you_go(
    scenario: SavedScenario, observation: SavedScenarioObservation | None, *, as_of: date
) -> dict[str, object] | None:
    """Ways to get a feel for the place. They read the trip and never write to it."""

    destination = scenario.destination_country
    if scenario.kind == SavedScenarioKind.SHOPPING or destination is None or observation is None:
        return None
    home = scenario.source_country.iso2 if scenario.source_country is not None else ""
    slug = scenario.destination_city.slug if scenario.destination_city is not None else ""
    cities = priced_cities(as_of=as_of)
    token = resolve_city_token(cities, f"{destination.iso2}:{slug}")
    query = urlencode({**({"home": home} if home else {}), "there": token})
    links = {
        "place": cities[token].city.name if token else destination.name,
        "usual_day_url": f"{reverse('usual_day')}?{query}" if token else "",
        "feel_url": f"{reverse('money_feel')}?{query}"
        if token and scenario.source_currency_id != scenario.destination_currency_id
        else "",
        "year_trip": trip_in_year_link(
            home=home,
            there=destination.iso2,
            currency_code=scenario.source_currency.code,
            amount=observation.input_amount,
        ),
    }
    return links if token or links["year_trip"] else None


def _scenario_detail_context(
    scenario: SavedScenario,
    *,
    spend_form: SavedScenarioSpendForm | None = None,
    local_context_requested: bool = False,
) -> dict[str, object]:
    initial_observation = (
        scenario.observations.filter(kind=SavedScenarioObservationKind.INITIAL)
        .order_by("recorded_at", "id")
        .first()
    )
    latest_observation = scenario.observations.order_by("-recorded_at", "-id").first()
    observation_history = tuple(scenario.observations.order_by("-recorded_at", "-id"))
    budget_item_rows = tuple(
        {
            "item": item,
            "label": category_name(item.category),
        }
        for item in scenario.budget_items.all()
    )
    spend_entries = tuple(scenario.spend_entries.all())
    as_of = timezone.localdate()
    rate_comparison = _scenario_rate_comparison_component(
        scenario,
        initial_observation=initial_observation,
        latest_observation=latest_observation,
    )
    trip_schedule = _scenario_schedule_component(
        scenario,
        as_of=as_of,
    )
    trip_budget = _scenario_trip_budget_component(
        scenario,
        initial_observation=initial_observation,
        spend_entries=spend_entries,
        as_of=as_of,
    )
    shopping = _scenario_shopping_component(
        scenario,
        initial_observation=initial_observation,
    )
    share_url = ""
    if latest_observation is not None:
        try:
            share_token = build_scenario_share_token(scenario, latest_observation)
        except ScenarioShareTokenError:
            logger.warning(
                "saved_scenario_share_snapshot_unavailable",
                extra={"scenario_id": scenario.pk},
            )
        else:
            share_url = f"{reverse('share_scenario_card')}?{urlencode({'snapshot': share_token})}"

    local_context = (
        _scenario_local_context(
            scenario,
            observation=latest_observation or initial_observation,
            as_of=as_of,
        )
        if local_context_requested
        else None
    )
    if spend_form is None:
        spend_form = SavedScenarioSpendForm(
            destination_currency_code=scenario.destination_currency.code,
            destination_minor_units=scenario.destination_currency.minor_units,
        )

    saved_notification_preferences = {
        preference.notification_type: preference
        for preference in notification_preferences_for_scenario(
            scenario.user,
            scenario_id=scenario.pk,
        )
    }
    notification_specs = (
        (
            ScenarioNotificationType.PRE_TRIP,
            ScenarioNotificationCadence.ONCE,
            scenario.travel_start_date is not None,
        ),
        (
            ScenarioNotificationType.CONTEXT_FRESHNESS,
            ScenarioNotificationCadence.WEEKLY,
            scenario.kind in (SavedScenarioKind.TRIP, SavedScenarioKind.BUDGET)
            and scenario.destination_country is not None,
        ),
        (
            ScenarioNotificationType.RATE_ALERT,
            ScenarioNotificationCadence.DAILY,
            initial_observation is not None,
        ),
    )
    notification_rows = []
    for notification_type, default_cadence, available in notification_specs:
        label, help_text = REMINDER_TEXTS[notification_type]
        preference = saved_notification_preferences.get(notification_type)
        notification_rows.append(
            {
                "notification_type": notification_type,
                "label": label,
                "help_text": help_text,
                "available": available,
                "preference": preference,
                "enabled": bool(preference and preference.enabled),
                "timezone": (preference.timezone if preference is not None else settings.TIME_ZONE),
                "cadence": (preference.cadence if preference is not None else default_cadence),
                "threshold": (
                    preference.rate_change_threshold_percent
                    if preference is not None
                    and preference.rate_change_threshold_percent is not None
                    else "2.0"
                ),
            }
        )

    if scenario.destination_country is None:
        place_text = _("No place chosen")
    elif scenario.destination_city is None:
        place_text = local_name(scenario.destination_country.name)
    else:
        place_text = local_name(
            place_label(scenario.destination_city.name, scenario.destination_country.name)
        )

    return {
        "scenario": scenario,
        "place_label": place_text,
        "same_currency": scenario.source_currency_id == scenario.destination_currency_id,
        "budget_item_rows": budget_item_rows,
        "initial_observation": initial_observation,
        "latest_observation": latest_observation,
        "observation_history": observation_history,
        "observation_history_count": len(observation_history),
        "rate_comparison": rate_comparison,
        "trip_schedule": trip_schedule,
        "trip_budget": trip_budget,
        "trip_cover": scenario.cover_scene,
        "before_you_go": _before_you_go(scenario, initial_observation, as_of=timezone.localdate()),
        "shopping": shopping,
        "local_context_requested": local_context_requested,
        "local_context": local_context,
        "local_context_url": (
            f"{reverse('saved_scenario_detail', args=(scenario.pk,))}"
            "?local_context=1#scenario-local-context-title"
        ),
        "local_context_hide_url": (
            f"{reverse('saved_scenario_detail', args=(scenario.pk,))}#scenario-local-context-title"
        ),
        "offline_snapshot_url": reverse("offline_trip_snapshot", args=(scenario.pk,)),
        "offline_snapshot_revision": (
            build_offline_snapshot_revision(scenario) if trip_budget is not None else ""
        ),
        "spend_entries": spend_entries,
        "spend_form": spend_form,
        "converter_url": _scenario_converter_url(scenario),
        "reopen_url": _scenario_reopen_url(scenario),
        "share_url": share_url,
        "camera_extraction_available": (
            scenario.kind == SavedScenarioKind.BUDGET
            and bool(settings.AI_CAMERA_EXTRACTION_ENABLED)
        ),
        "notification_rows": tuple(notification_rows),
    }


def _owned_scenario_for_detail(request: HttpRequest, scenario_id: int) -> SavedScenario:
    return get_object_or_404(
        SavedScenario.objects.select_related(
            "user",
            "source_currency",
            "destination_currency",
            "source_country",
            "destination_country",
            "destination_city",
        )
        .select_related("shopping_assumptions")
        .prefetch_related(
            "budget_items",
            "spend_entries",
            "observations",
        ),
        pk=scenario_id,
        user=request.user,
    )


def _place_name(country: Country, city: City | None) -> str:
    return local_name(city.name if city is not None else country.name)


def _scenario_metadata_from_snapshot(
    snapshot: TrustedBudgetContextSnapshot,
) -> tuple[Currency, Currency, Country, City | None]:
    source_currency = Currency.objects.get(code=snapshot.conversion.quote.base_currency)
    destination_currency = Currency.objects.get(code=snapshot.conversion.quote.quote_currency)
    destination_country = Country.objects.get(
        iso2=snapshot.destination_country_code,
        is_active=True,
    )
    destination_city = None
    if snapshot.destination_city_slug:
        destination_city = City.objects.get(
            country=destination_country,
            slug=snapshot.destination_city_slug,
            is_active=True,
        )
    return source_currency, destination_currency, destination_country, destination_city


def trip_spec_from_snapshot(
    snapshot: TrustedBudgetContextSnapshot,
    *,
    title: str,
    start_date: date | None,
    end_date: date | None,
    days: int = 0,
    people: int = 1,
) -> SavedScenarioSpec:
    """Describe a trip from a trusted conversion, wherever the trip was kept before."""

    (
        source_currency,
        destination_currency,
        destination_country,
        destination_city,
    ) = _scenario_metadata_from_snapshot(snapshot)
    return SavedScenarioSpec(
        kind=SavedScenarioKind.TRIP,
        title=title
        or _("%(name)s trip") % {"name": _place_name(destination_country, destination_city)},
        source_currency=source_currency,
        destination_currency=destination_currency,
        source_country=None,
        destination_country=destination_country,
        destination_city=destination_city,
        source_amount=snapshot.conversion.input_amount,
        duration_days=days or None,
        travelers=people,
        travel_start_date=start_date,
        travel_end_date=end_date,
    )


def _back_to_answer(request: HttpRequest) -> HttpResponse:
    """The page the trip was saved from, when it is one of ours."""

    back = str(request.POST.get("back") or "")
    if back and url_has_allowed_host_and_scheme(
        back, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(back)
    return redirect("converter")


@login_required
@require_POST
def save_trip_scenario(request: HttpRequest) -> HttpResponse:
    token = str(request.POST.get("trip_context_token") or "")
    back = _back_to_answer(request)
    try:
        snapshot = load_budget_context_snapshot_token(token)
    except BudgetContextTokenError as exc:
        logger.warning(
            "saved_trip_scenario_rejected",
            extra={"error_code": "invalid_trip_context", "detail_code": str(exc)},
        )
        messages.error(
            request,
            _("This trip context is no longer valid. Run the conversion again before saving."),
        )
        return back

    planning_form = SavedScenarioPlanningForm(request.POST)
    if not planning_form.is_valid():
        logger.warning(
            "saved_trip_scenario_rejected",
            extra={
                "error_code": "invalid_trip_planning",
                "form_fields": sorted(planning_form.errors.keys()),
            },
        )
        first_error = next(
            (str(message) for errors in planning_form.errors.values() for message in errors),
            _("The saved trip details are invalid."),
        )
        messages.error(request, _("Could not save this trip: %(exc)s") % {"exc": first_error})
        return back

    try:
        spec = trip_spec_from_snapshot(
            snapshot,
            title=str(planning_form.cleaned_data.get("title") or ""),
            start_date=planning_form.cleaned_data.get("travel_start_date"),
            end_date=planning_form.cleaned_data.get("travel_end_date"),
            days=planning_form.cleaned_data.get("stay_days") or 0,
            people=planning_form.cleaned_data["travelers"],
        )
    except (Currency.DoesNotExist, Country.DoesNotExist, City.DoesNotExist) as exc:
        logger.warning(
            "saved_trip_scenario_rejected",
            extra={
                "error_code": "destination_metadata_missing",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            _("The saved destination metadata is no longer available. Run the conversion again."),
        )
        return back
    except DatabaseError as exc:
        logger.warning(
            "saved_trip_scenario_rejected",
            extra={
                "error_code": "metadata_database_unavailable",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            _("Saved trips are temporarily unavailable. Your conversion was not changed."),
        )
        return back

    try:
        scenario = create_saved_scenario(
            request.user,
            spec=spec,
            conversion=snapshot.conversion,
        )
    except SavedScenarioError as exc:
        logger.warning(
            "saved_trip_scenario_rejected",
            extra={"error_code": "scenario_domain_rejected", "detail_code": str(exc)},
        )
        messages.error(request, _("Could not save this trip: %(exc)s") % {"exc": exc})
        return back
    except DatabaseError as exc:
        logger.warning(
            "saved_trip_scenario_rejected",
            extra={
                "error_code": "scenario_database_unavailable",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            _("Saved trips are temporarily unavailable. Your conversion was not changed."),
        )
        return back

    messages.success(request, _("Trip saved to your account."))
    note(request, Event.TRIP_SAVED)
    return redirect("saved_scenario_detail", scenario_id=scenario.pk)


@login_required
@require_POST
def save_budget_scenario(request: HttpRequest) -> HttpResponse:
    submitted_budget_token = str(request.POST.get("budget_context_token") or "")
    payment_budget_token = str(request.POST.get("payment_budget_token") or "")
    payment_handoff = None
    token = submitted_budget_token

    if payment_budget_token:
        try:
            payment_handoff = load_payment_budget_handoff_token(payment_budget_token)
        except PaymentBudgetHandoffTokenError as exc:
            logger.warning(
                "saved_budget_scenario_rejected",
                extra={"error_code": "invalid_payment_budget_handoff", "detail_code": str(exc)},
            )
            messages.error(
                request,
                "This payment-adjusted budget is no longer valid. Recalculate the payment estimate.",
            )
            return redirect("converter")
        if (
            submitted_budget_token
            and payment_handoff.budget_context_token != submitted_budget_token
        ):
            logger.warning(
                "saved_budget_scenario_rejected",
                extra={"error_code": "payment_budget_context_mismatch"},
            )
            messages.error(
                request,
                "The saved budget basis no longer matches this conversion. Reopen budget planning.",
            )
            return redirect("converter")
        token = payment_handoff.budget_context_token

    try:
        snapshot = load_budget_context_snapshot_token(token)
    except BudgetContextTokenError as exc:
        logger.warning(
            "saved_budget_scenario_rejected",
            extra={"error_code": "invalid_budget_context", "detail_code": str(exc)},
        )
        messages.error(
            request,
            "This budget context is no longer valid. Run the conversion again before saving.",
        )
        return redirect("converter")

    try:
        (
            source_currency,
            destination_currency,
            destination_country,
            destination_city,
        ) = _scenario_metadata_from_snapshot(snapshot)
    except (Currency.DoesNotExist, Country.DoesNotExist, City.DoesNotExist) as exc:
        logger.warning(
            "saved_budget_scenario_rejected",
            extra={
                "error_code": "destination_metadata_missing",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            "The saved destination metadata is no longer available. Run the conversion again.",
        )
        return redirect("converter")
    except DatabaseError as exc:
        logger.warning(
            "saved_budget_scenario_rejected",
            extra={
                "error_code": "metadata_database_unavailable",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            "Saved scenarios are temporarily unavailable. Your conversion was not changed.",
        )
        return redirect("converter")

    # The signed snapshot already establishes the trusted conversion and
    # destination scope. Re-validate only the explicit user assumptions here;
    # saving must not depend on a second live local-price lookup.
    form = BudgetInterpretationForm(request.POST, category_options=())
    if not form.is_valid():
        logger.warning(
            "saved_budget_scenario_rejected",
            extra={
                "error_code": "invalid_budget_assumptions",
                "form_fields": sorted(form.errors.keys()),
            },
        )
        messages.error(
            request,
            "The budget assumptions changed or are invalid. Interpret the budget again before saving.",
        )
        return redirect("converter")

    assumptions = form.cleaned_data.get("budget_assumptions")
    if not isinstance(assumptions, BudgetAssumptions):
        raise RuntimeError("Valid budget scenario form returned no BudgetAssumptions.")

    planning_form = SavedScenarioPlanningForm(request.POST)
    if not planning_form.is_valid():
        logger.warning(
            "saved_budget_scenario_rejected",
            extra={
                "error_code": "invalid_trip_planning",
                "form_fields": sorted(planning_form.errors.keys()),
            },
        )
        first_error = next(
            (str(message) for errors in planning_form.errors.values() for message in errors),
            _("The saved trip details are invalid."),
        )
        messages.error(request, f"Could not save trip timing: {first_error}")
        return redirect("converter")

    raw_title = str(planning_form.cleaned_data.get("title") or "")
    title = raw_title or _("%(name)s budget") % {
        "name": _place_name(destination_country, destination_city)
    }

    saved_budget_basis = SavedScenarioBudgetBasis.REFERENCE_CONVERSION
    planning_destination_amount = None
    fx_markup_percent = None
    source_fixed_fee = None
    destination_fixed_fee = None
    if payment_handoff is not None:
        try:
            estimate = estimate_payment_value(
                source_budget=snapshot.conversion.input_amount,
                reference_destination_amount=snapshot.conversion.output_amount,
                rate=snapshot.conversion.quote.rate,
                fx_markup_percent=payment_handoff.fx_markup_percent,
                source_fixed_fee=payment_handoff.source_fixed_fee,
                destination_fixed_fee=payment_handoff.destination_fixed_fee,
                destination_minor_units=destination_currency.minor_units,
            )
        except PaymentEstimateError as exc:
            logger.warning(
                "saved_budget_scenario_rejected",
                extra={
                    "error_code": "invalid_payment_assumptions",
                    "detail_code": exc.__class__.__name__,
                },
            )
            messages.error(
                request,
                "These payment assumptions can no longer be saved safely. "
                "Recalculate the payment estimate.",
            )
            return redirect("converter")
        saved_budget_basis = SavedScenarioBudgetBasis.PAYMENT_ESTIMATE
        planning_destination_amount = estimate.estimated_destination_amount
        fx_markup_percent = estimate.fx_markup_percent
        source_fixed_fee = estimate.source_fixed_fee
        destination_fixed_fee = estimate.destination_fixed_fee

    spec = SavedScenarioSpec(
        kind=SavedScenarioKind.BUDGET,
        title=title,
        source_currency=source_currency,
        destination_currency=destination_currency,
        source_country=None,
        destination_country=destination_country,
        destination_city=destination_city,
        source_amount=snapshot.conversion.input_amount,
        budget_basis=saved_budget_basis,
        planning_destination_amount=planning_destination_amount,
        fx_markup_percent=fx_markup_percent,
        source_fixed_fee=source_fixed_fee,
        destination_fixed_fee=destination_fixed_fee,
        duration_days=assumptions.duration_days,
        travelers=assumptions.travelers,
        travel_start_date=planning_form.cleaned_data.get("travel_start_date"),
        travel_end_date=planning_form.cleaned_data.get("travel_end_date"),
        budget_categories=assumptions.categories,
    )

    try:
        scenario = create_saved_scenario(
            request.user,
            spec=spec,
            conversion=snapshot.conversion,
        )
    except SavedScenarioError as exc:
        logger.warning(
            "saved_budget_scenario_rejected",
            extra={"error_code": "scenario_domain_rejected", "detail_code": str(exc)},
        )
        messages.error(request, _("Could not save this budget: %(exc)s") % {"exc": exc})
        return redirect("converter")
    except DatabaseError as exc:
        logger.warning(
            "saved_budget_scenario_rejected",
            extra={
                "error_code": "scenario_database_unavailable",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            "Saved scenarios are temporarily unavailable. Your conversion was not changed.",
        )
        return redirect("converter")

    messages.success(request, _("Budget saved to your account."))
    note(request, Event.TRIP_SAVED)
    return redirect("saved_scenario_detail", scenario_id=scenario.pk)


@login_required
@require_POST
def save_shopping_scenario(request: HttpRequest) -> HttpResponse:
    token = str(request.POST.get("shopping_context_token") or "")
    try:
        snapshot = load_shopping_context_snapshot_token(token)
    except ShoppingContextTokenError as exc:
        logger.warning(
            "saved_shopping_scenario_rejected",
            extra={"error_code": str(exc)},
        )
        messages.error(
            request,
            "This Shopping estimate is no longer valid. Recalculate it before saving.",
        )
        return redirect("shopping_calculation")

    try:
        currencies = Currency.objects.in_bulk(
            [
                snapshot.conversion.quote.base_currency,
                snapshot.conversion.quote.quote_currency,
            ],
            field_name="code",
        )
        source_currency = currencies[snapshot.conversion.quote.base_currency]
        destination_currency = currencies[snapshot.conversion.quote.quote_currency]
        source_country = None
        if snapshot.purchase_country_code:
            source_country = Country.objects.get(
                iso2=snapshot.purchase_country_code,
                is_active=True,
            )
    except (KeyError, Country.DoesNotExist) as exc:
        logger.warning(
            "saved_shopping_scenario_rejected",
            extra={
                "error_code": "shopping_metadata_missing",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            "The Shopping currency or country metadata is no longer available. Recalculate it.",
        )
        return redirect("shopping_calculation")
    except DatabaseError as exc:
        logger.warning(
            "saved_shopping_scenario_rejected",
            extra={
                "error_code": "metadata_database_unavailable",
                "detail_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            "Saved scenarios are temporarily unavailable. Your Shopping estimate was not changed.",
        )
        return redirect("shopping_calculation")

    raw_title = str(request.POST.get("title") or "").strip()
    if len(raw_title) > 120:
        messages.error(request, "Shopping scenario title must be 120 characters or fewer.")
        return redirect("shopping_calculation")
    title = raw_title or (
        _("%(name)s purchase") % {"name": local_name(source_country.name)}
        if source_country is not None
        else _("%(code)s purchase") % {"code": source_currency.code}
    )

    try:
        scenario = create_saved_scenario(
            request.user,
            spec=SavedScenarioSpec(
                kind=SavedScenarioKind.SHOPPING,
                title=title,
                source_currency=source_currency,
                destination_currency=destination_currency,
                source_country=source_country,
                source_amount=snapshot.conversion.input_amount,
                shopping_assumptions=snapshot.assumptions,
            ),
            conversion=snapshot.conversion,
        )
    except SavedScenarioError as exc:
        messages.error(request, _("Could not save Shopping estimate: %(exc)s") % {"exc": exc})
        return redirect("shopping_calculation")
    except DatabaseError:
        logger.exception("saved_shopping_scenario_persistence_unavailable")
        messages.error(
            request,
            "The Shopping estimate could not be saved. Your calculated result was not changed.",
        )
        return redirect("shopping_calculation")

    messages.success(request, _("Shopping estimate saved to your account."))
    note(request, Event.TRIP_SAVED)
    return redirect("saved_scenario_detail", scenario_id=scenario.pk)


@login_required
@never_cache
@require_POST
def review_shopping_spend(request: HttpRequest, scenario_id: int) -> HttpResponse:
    """Show an explicit spend review; never persist an estimate as a purchase."""

    scenario = _owned_scenario_for_detail(request, scenario_id)
    if scenario.kind != SavedScenarioKind.BUDGET or scenario.destination_country is None:
        raise Http404("Shopping spend review is available only for country-scoped budgets.")

    token = str(request.POST.get("shopping_context_token") or "")
    try:
        snapshot = load_shopping_context_snapshot_token(token)
    except ShoppingContextTokenError:
        return HttpResponse(
            _("This Shopping estimate has expired or is invalid. Recalculate before reviewing."),
            status=422,
            content_type="text/plain",
        )

    if (
        snapshot.purchase_country_code != scenario.destination_country.iso2
        or snapshot.conversion.quote.base_currency != scenario.destination_currency.code
    ):
        return HttpResponse(
            _("The purchase country and currency must match this saved trip."),
            status=422,
            content_type="text/plain",
        )

    try:
        amount = parse_amount_text(
            format(snapshot.assumptions.purchase_total, "f"),
            minor_units=scenario.destination_currency.minor_units,
        )
    except ValidationError:
        return HttpResponse(
            _("The proposed spend does not match this trip currency's precision."),
            status=422,
            content_type="text/plain",
        )
    if amount <= 0:
        return HttpResponse(
            _("Only positive, user-confirmed amounts can be recorded."),
            status=422,
            content_type="text/plain",
        )

    proposed_amount = _decimal_input_text(amount)
    form = SavedScenarioSpendForm(
        destination_currency_code=scenario.destination_currency.code,
        destination_minor_units=scenario.destination_currency.minor_units,
        initial={"amount": proposed_amount},
    )
    context = _scenario_detail_context(scenario, spend_form=form)
    context["shopping_spend_review"] = {
        "amount": proposed_amount,
        "currency": scenario.destination_currency.code,
        # Display only the user-entered composition from the verified signed token.
        # No additional rate, price lookup, or saved expense is created here.
        "item_price": _decimal_input_text(snapshot.assumptions.item_price),
        "shipping": _decimal_input_text(snapshot.assumptions.shipping),
        "known_fees": _decimal_input_text(snapshot.assumptions.known_fees),
        "fx_markup_percent": _decimal_input_text(snapshot.assumptions.fx_markup_percent),
        "has_fx_markup": snapshot.assumptions.fx_markup_percent > 0,
    }
    return render(request, "travel/saved_scenario_detail.html", context)


@login_required
@never_cache
@require_GET
def saved_scenario_detail(request: HttpRequest, scenario_id: int) -> HttpResponse:
    scenario = _owned_scenario_for_detail(request, scenario_id)
    note_saved_plan(
        request,
        saved_on=timezone.localtime(scenario.created_at).date(),
        start=scenario.travel_start_date,
        end=scenario.travel_end_date,
    )
    return render(
        request,
        "travel/saved_scenario_detail.html",
        _scenario_detail_context(
            scenario,
            local_context_requested=request.GET.get("local_context") == "1",
        ),
    )


@login_required
@never_cache
@require_POST
def add_saved_scenario_spend(request: HttpRequest, scenario_id: int) -> HttpResponse:
    scenario = _owned_scenario_for_detail(request, scenario_id)
    if scenario.kind != SavedScenarioKind.BUDGET:
        raise Http404("Confirmed spend is available only for saved budget scenarios.")

    form = SavedScenarioSpendForm(
        request.POST,
        destination_currency_code=scenario.destination_currency.code,
        destination_minor_units=scenario.destination_currency.minor_units,
    )
    if not form.is_valid():
        return render(
            request,
            "travel/saved_scenario_detail.html",
            _scenario_detail_context(scenario, spend_form=form),
            status=422,
        )

    amount = form.cleaned_data.get("amount_decimal")
    submission_key = form.cleaned_data.get("submission_key")
    if not isinstance(amount, Decimal):
        raise RuntimeError("Valid spend form returned no Decimal amount.")
    if submission_key is None:
        raise RuntimeError("Valid spend form returned no submission key.")

    try:
        record_scenario_spend(
            scenario,
            amount=amount,
            submission_key=submission_key,
        )
    except SavedScenarioError as exc:
        messages.error(request, _("Could not add this spending: %(exc)s") % {"exc": exc})
        return redirect("saved_scenario_detail", scenario_id=scenario.pk)
    except DatabaseError:
        logger.exception(
            "saved_scenario_spend_persistence_unavailable",
            extra={"scenario_id": scenario.pk},
        )
        messages.error(
            request,
            "Spending is temporarily unavailable. Your budget was not changed.",
        )
        return redirect("saved_scenario_detail", scenario_id=scenario.pk)

    messages.success(request, _("Added to your spending."))
    return redirect("saved_scenario_detail", scenario_id=scenario.pk)


@login_required
@require_POST
def delete_saved_scenario_spend(
    request: HttpRequest,
    scenario_id: int,
    entry_id: int,
) -> HttpResponse:
    with transaction.atomic():
        scenario = get_object_or_404(
            SavedScenario.objects.select_for_update(),
            pk=scenario_id,
            user=request.user,
        )
        entry = get_object_or_404(
            SavedScenarioSpendEntry.objects.select_for_update(),
            pk=entry_id,
            scenario=scenario,
        )
        scenario_id_value = scenario.pk
        entry.delete()
        scenario.save(update_fields=("updated_at",))
    messages.success(request, _("Removed from your spending."))
    return redirect("saved_scenario_detail", scenario_id=scenario_id_value)


@login_required
@require_POST
def recheck_saved_scenario(request: HttpRequest, scenario_id: int) -> HttpResponse:
    scenario = get_object_or_404(
        SavedScenario.objects.select_related(
            "source_currency",
            "destination_currency",
        ),
        pk=scenario_id,
        user=request.user,
    )
    back = (
        "trip_check" if request.POST.get("return_to") == "trip_check" else "saved_scenario_detail"
    )
    latest_before = scenario.observations.order_by("-recorded_at", "-id").first()

    try:
        gateway = build_latest_quote_gateway()
        conversion = quote_conversion(
            amount=scenario.source_amount,
            base_currency=scenario.source_currency.code,
            quote_currency=scenario.destination_currency.code,
            quote_minor_units=scenario.destination_currency.minor_units,
            gateway=gateway,
        )
    except FxConfigurationError:
        logger.exception(
            "saved_scenario_recheck_fx_configuration_error",
            extra={"scenario_id": scenario.pk},
        )
        messages.error(
            request,
            "The latest rate is temporarily unavailable. The rate you saved was not changed.",
        )
        return redirect(back, scenario_id=scenario.pk)
    except (FxProviderError, FxDomainError) as exc:
        logger.warning(
            "saved_scenario_recheck_fx_unavailable",
            extra={
                "scenario_id": scenario.pk,
                "error_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            "The latest rate is temporarily unavailable. The rate you saved was not changed.",
        )
        return redirect(back, scenario_id=scenario.pk)

    try:
        observation = record_scenario_recheck(scenario, conversion=conversion)
    except SavedScenarioError as exc:
        messages.error(request, _("Could not check the rate: %(exc)s") % {"exc": exc})
        return redirect(back, scenario_id=scenario.pk)
    except DatabaseError:
        logger.exception(
            "saved_scenario_recheck_persistence_unavailable",
            extra={"scenario_id": scenario.pk},
        )
        messages.error(
            request,
            "We got the latest rate but could not save it. The rates you kept were not changed.",
        )
        return redirect(back, scenario_id=scenario.pk)

    if latest_before is not None and observation.pk == latest_before.pk:
        messages.info(
            request,
            "The rate has not changed since your last check.",
        )
    else:
        messages.success(
            request,
            _("New rate added. The one you saved stays to compare with."),
        )
    return redirect(back, scenario_id=scenario.pk)


@login_required
@require_POST
def delete_saved_scenario(request: HttpRequest, scenario_id: int) -> HttpResponse:
    scenario = get_object_or_404(
        SavedScenario,
        pk=scenario_id,
        user=request.user,
    )
    scenario.delete()
    messages.success(request, _("Removed from your account."))
    return redirect("saved_state")
