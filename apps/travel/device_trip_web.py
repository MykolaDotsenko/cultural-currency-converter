"""Endpoints for trips kept in one browser. Only an explicit import writes to the database."""

from __future__ import annotations

import json
import logging
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from django.db import DatabaseError
from django.http import HttpRequest, JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.common.country_text import local_name, place_label
from apps.common.counts import starts_text
from apps.common.number_text import group_thousands
from apps.common.result_link import result_url
from apps.countries.models import City, Country, Currency
from apps.countries.scene_presentation import country_scene_component
from apps.exchange.config import FxConfigurationError
from apps.exchange.domain import ConversionResult, FxDomainError
from apps.exchange.enough_presentation import enough_url, stay_words
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion
from apps.exchange.web.gateways import build_latest_quote_gateway
from apps.measurement.counting import note
from apps.measurement.models import Event
from apps.travel.device_trips import (
    MAX_DEVICE_TRIP_TOKEN_LENGTH,
    MAX_DEVICE_TRIPS,
    DeviceTrip,
    DeviceTripTokenError,
    build_device_trip_token,
    load_device_trip_token,
)
from apps.travel.forms import SavedScenarioPlanningForm
from apps.travel.scenario_schedule import TripScheduleState, evaluate_trip_schedule
from apps.travel.scenario_web import trip_spec_from_snapshot
from apps.travel.scenarios import SavedScenarioError, create_saved_scenario

logger = logging.getLogger("cultural_currency.travel")

_MAX_BODY_BYTES = MAX_DEVICE_TRIPS * (MAX_DEVICE_TRIP_TOKEN_LENGTH + 16)


@never_cache
@require_POST
def create_device_trip(request: HttpRequest) -> JsonResponse:
    """Sign the shown result for this browser. Nothing is stored here."""

    form = SavedScenarioPlanningForm(request.POST)
    if not form.is_valid():
        message = next(str(text) for errors in form.errors.values() for text in errors)
        return _error(message)
    try:
        trip_id, token = build_device_trip_token(
            str(request.POST.get("trip_context_token") or ""),
            title=form.cleaned_data["title"],
            start_date=form.cleaned_data["travel_start_date"],
            end_date=form.cleaned_data["travel_end_date"],
            days=form.cleaned_data["stay_days"] or 0,
            people=form.cleaned_data["travelers"],
        )
    except DeviceTripTokenError:
        return _error(_("This result is too old to save. Convert again, then save the trip."))
    note(request, Event.TRIP_KEPT)
    return JsonResponse({"id": str(trip_id), "token": token})


@never_cache
@require_POST
def device_trip_cards(request: HttpRequest) -> JsonResponse:
    """Draw the cards for the trips this browser holds, in the order it sent them."""

    tokens = _tokens(request)
    if tokens is None:
        return _error(_("These trips could not be read."))
    return JsonResponse({"cards": [_card_html(token) for token in tokens]})


@never_cache
@require_POST
def check_device_trip(request: HttpRequest) -> JsonResponse:
    """Compare one kept trip with the latest reference rate, only when asked."""

    tokens = _tokens(request)
    if tokens is None or len(tokens) != 1:
        return _error(_("This trip could not be read."))
    try:
        trip = load_device_trip_token(tokens[0])
        saved = trip.snapshot.conversion
        latest = quote_conversion(
            amount=saved.input_amount,
            base_currency=saved.quote.base_currency,
            quote_currency=saved.quote.quote_currency,
            quote_minor_units=Currency.objects.get(code=saved.quote.quote_currency).minor_units,
            gateway=build_latest_quote_gateway(),
        )
    except (DeviceTripTokenError, Currency.DoesNotExist):
        return _error(_("This trip could not be read."))
    except (FxConfigurationError, FxProviderError, FxDomainError, DatabaseError) as exc:
        logger.warning("device_trip_check_unavailable", extra={"error_code": type(exc).__name__})
        return _error(
            _("The latest rate is not available right now. Your trip is safe."), status=503
        )
    return JsonResponse({"cards": [_card_html(tokens[0], latest=latest)]})


@never_cache
@require_POST
def import_device_trips(request: HttpRequest) -> JsonResponse:
    """Move kept trips to the signed-in account. Sending the same trip twice saves it once."""

    if not request.user.is_authenticated:
        return _error(_("Sign in to move trips to your account."), status=401)
    tokens = _tokens(request)
    if tokens is None:
        return _error(_("These trips could not be read."))
    return JsonResponse({"results": [_import(request.user, token) for token in tokens]})


def _import(user: Any, token: str) -> dict[str, object]:
    try:
        trip = load_device_trip_token(token)
        create_saved_scenario(
            user,
            spec=trip_spec_from_snapshot(
                trip.snapshot,
                title=trip.title,
                start_date=trip.start_date,
                end_date=trip.end_date,
                days=trip.days,
                people=trip.people,
            ),
            conversion=trip.snapshot.conversion,
            import_key=trip.trip_id,
        )
    except (DeviceTripTokenError, SavedScenarioError, ObjectDoesNotExist) as exc:
        logger.warning("device_trip_import_rejected", extra={"error_code": type(exc).__name__})
        message = (
            str(exc) if isinstance(exc, SavedScenarioError) else _("It can no longer be read.")
        )
        return {"imported": False, "message": message}
    except DatabaseError as exc:
        logger.warning("device_trip_import_unavailable", extra={"error_code": type(exc).__name__})
        return {"imported": False, "message": _("Saved trips are not available right now.")}
    return {"imported": True}


def _error(message: str, *, status: int = 400) -> JsonResponse:
    return JsonResponse({"error": {"message": message}}, status=status)


def _tokens(request: HttpRequest) -> list[str] | None:
    body = request.body
    if request.content_type != "application/json" or len(body) > _MAX_BODY_BYTES:
        return None
    try:
        payload = json.loads(body)
    except ValueError:
        return None
    tokens = payload.get("tokens") if isinstance(payload, dict) else None
    if not isinstance(tokens, list) or not 0 < len(tokens) <= MAX_DEVICE_TRIPS:
        return None
    return tokens if all(isinstance(token, str) for token in tokens) else None


def _card_html(token: str, *, latest: ConversionResult | None = None) -> str:
    try:
        card = _card(load_device_trip_token(token), latest=latest)
    except (DeviceTripTokenError, ObjectDoesNotExist):
        card = None
    return render_to_string("travel/device_trip_card.html", {"card": card})


def _card(trip: DeviceTrip, *, latest: ConversionResult | None) -> dict[str, object]:
    snapshot, saved = trip.snapshot, trip.snapshot.conversion
    base, quote = saved.quote.base_currency, saved.quote.quote_currency
    country = Country.objects.get(iso2=snapshot.destination_country_code)
    city = City.objects.filter(country=country, slug=snapshot.destination_city_slug).first()
    units = {
        currency.code: currency.minor_units
        for currency in Currency.objects.filter(code__in={base, quote})
    }
    place = place_label(city.name if city else "", country.name)
    params = {
        "convert": "1",
        "amount": f"{saved.input_amount.normalize():f}",
        "source_currency": base,
        "destination_currency": quote,
        "destination_country": country.iso2,
    }
    if city:
        params["destination_city_slug"] = city.slug
    return {
        "id": str(trip.trip_id),
        "title": trip.title
        or _("%(name)s trip") % {"name": local_name(city.name if city else country.name)},
        "place": place,
        "when": _when(trip),
        "scene": country_scene_component(country.iso2),
        "amount": _money(saved.input_amount, base, units),
        "saved": _money(saved.output_amount, quote, units),
        "saved_on": saved.quote.effective_date,
        "exact": base == quote,
        "stay": stay_words(trip.days, trip.people) if trip.days else "",
        "enough_url": enough_url(
            amount=saved.input_amount,
            currency_code=base,
            there=f"{country.iso2}:{city.slug}",
            days=trip.days,
            people=trip.people,
        )
        if trip.days and city
        else "",
        "latest": _latest(saved, latest, units) if latest else None,
        "convert_url": result_url(params),
    }


def _latest(
    saved: ConversionResult, latest: ConversionResult, units: dict[str, int]
) -> dict[str, object]:
    code = saved.quote.quote_currency
    change = latest.output_amount - saved.output_amount
    percent = ((latest.quote.rate / saved.quote.rate - 1) * 100).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_EVEN
    )
    if change:
        words = (
            _("%(money)s more than when you saved it")
            if change > 0
            else _("%(money)s less than when you saved it")
        )
        text = words % {"money": _money(abs(change), code, units)}
        if percent:
            text += f" ({percent:+f}%)"
    else:
        text = _("The same as when you saved it")
    return {
        "amount": _money(latest.output_amount, code, units),
        "on": latest.quote.effective_date,
        "change": text,
        "stale": latest.stale,
    }


def _money(amount: Decimal, code: str, units: dict[str, int]) -> str:
    text = f"{amount:.{units.get(code, 2)}f}"
    if "." in text and not text.partition(".")[2].strip("0"):
        text = text.partition(".")[0]
    return f"{group_thousands(text)} {code}"


def _when(trip: DeviceTrip) -> str:
    schedule = evaluate_trip_schedule(
        start_date=trip.start_date, end_date=trip.end_date, as_of=timezone.localdate()
    )
    if schedule.state is TripScheduleState.UPCOMING:
        days = schedule.days_until_start
        return starts_text(days)
    return {
        TripScheduleState.UNSCHEDULED: _("Dates not set"),
        TripScheduleState.ACTIVE: _("You are there now"),
        TripScheduleState.STARTED: _("Under way"),
        TripScheduleState.ENDED: _("Finished"),
    }[schedule.state]
