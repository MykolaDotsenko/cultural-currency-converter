from __future__ import annotations

import logging
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.exchange.camera import (
    make_camera_candidate_token,
    make_confirmed_camera_amount_token,
)
from apps.exchange.camera_service import build_camera_extraction_service
from apps.exchange.city_prices import place_prices, priced_cities, resolve_city_token
from apps.exchange.price_check import CHECK_ITEMS
from apps.exchange.price_check_presentation import price_check_url
from apps.exchange.web.photo_scan import CameraServiceFactory, CameraUploadForm, scan_photo
from apps.travel.camera_forms import (
    CameraCandidateConfirmationForm,
    CameraConfirmedSpendForm,
)
from apps.travel.camera_scope import camera_scope_for_scenario
from apps.travel.camera_spend import CameraSpendHandoffError, record_confirmed_camera_spend
from apps.travel.models import SavedScenario, SavedScenarioKind

logger = logging.getLogger("cultural_currency.travel")


def _decimal_display_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _owned_budget_scenario(request: HttpRequest, scenario_id: int) -> SavedScenario:
    scenario = get_object_or_404(
        SavedScenario.objects.select_related(
            "source_currency",
            "destination_currency",
            "destination_country",
            "destination_city",
        ),
        pk=scenario_id,
        user=request.user,
    )
    if scenario.kind != SavedScenarioKind.BUDGET:
        raise Http404("Camera spend confirmation requires a saved budget scenario.")
    return scenario


def _base_context(
    scenario: SavedScenario,
    *,
    upload_form: CameraUploadForm | None = None,
) -> dict[str, object]:
    return {
        "scenario": scenario,
        "upload_form": upload_form or CameraUploadForm(),
        "candidate_rows": (),
        "confirmation_form": None,
        "confirmed_amount": None,
        "confirmed_camera_token": "",
        "provider_unavailable": False,
    }


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def camera_scan_saved_scenario(
    request: HttpRequest,
    scenario_id: int,
    *,
    service_factory: CameraServiceFactory | None = None,
) -> HttpResponse:
    """Ephemerally extract and confirm one destination-currency amount.

    This endpoint never persists the uploaded image or the confirmed amount.
    Persistence into Trip Budget Remaining is a separate explicit handoff.
    """

    scenario = _owned_budget_scenario(request, scenario_id)
    context = _base_context(scenario)

    if request.method == "GET":
        return render(request, "travel/camera_scan.html", context)

    action = request.POST.get("action", "scan")
    if action == "confirm":
        return _confirm_candidate(request, scenario, context)
    if action != "scan":
        raise Http404("Unknown camera action.")

    upload_form = CameraUploadForm(request.POST, request.FILES)
    context["upload_form"] = upload_form
    scan = scan_photo(
        request,
        upload_form,
        expected_currency=scenario.destination_currency.code,
        service_factory=service_factory or build_camera_extraction_service,
    )
    delivery = scan.delivery
    if delivery is None:
        context["quota_refusal"] = scan.refusal
        context["provider_unavailable"] = scan.unavailable
        response = render(request, "travel/camera_scan.html", context, status=scan.status)
        if scan.refusal is not None:
            response["Retry-After"] = str(scan.refusal.retry_after)
        return response

    scope = camera_scope_for_scenario(scenario.pk)
    candidate_rows: list[dict[str, object]] = []
    for index, candidate in enumerate(delivery.extraction.candidates, start=1):
        currency_matches = (
            not candidate.currency_code
            or candidate.currency_code == scenario.destination_currency.code
        )
        token = make_camera_candidate_token(candidate, scope=scope) if currency_matches else ""
        form = (
            CameraCandidateConfirmationForm(
                scenario_id=scenario.pk,
                destination_currency_code=scenario.destination_currency.code,
                destination_minor_units=scenario.destination_currency.minor_units,
                initial={
                    "candidate_token": token,
                    "amount": format(candidate.amount, "f"),
                },
                auto_id=f"id_candidate_{index}_%s",
            )
            if currency_matches
            else None
        )
        candidate_rows.append(
            {
                "candidate": candidate,
                "form": form,
                "currency_matches": currency_matches,
                "display_amount": _decimal_display_text(candidate.amount),
                "display_currency": candidate.currency_code or scenario.destination_currency.code,
            }
        )

    context["candidate_rows"] = tuple(candidate_rows)
    context["image_dimensions"] = f"{delivery.image_width} x {delivery.image_height}"
    return render(request, "travel/camera_scan.html", context)


def _confirm_candidate(
    request: HttpRequest,
    scenario: SavedScenario,
    context: dict[str, object],
) -> HttpResponse:
    form = CameraCandidateConfirmationForm(
        request.POST,
        scenario_id=scenario.pk,
        destination_currency_code=scenario.destination_currency.code,
        destination_minor_units=scenario.destination_currency.minor_units,
    )
    context["confirmation_form"] = form
    if not form.is_valid():
        return render(request, "travel/camera_scan.html", context, status=422)

    amount = form.cleaned_data.get("confirmed_amount")
    if amount is None:
        raise RuntimeError("Valid camera confirmation returned no amount.")

    scope = camera_scope_for_scenario(scenario.pk)
    context["confirmed_amount"] = amount
    context["confirmed_amount_display"] = _decimal_display_text(amount)
    context["confirmed_camera_token"] = make_confirmed_camera_amount_token(
        scope=scope,
        amount=amount,
        currency_code=scenario.destination_currency.code,
    )
    context["usual_price"] = _usual_price(scenario, amount)
    return render(request, "travel/camera_confirmed.html", context)


def _usual_price(scenario: SavedScenario, amount: Decimal) -> dict[str, object] | None:
    """Links that put the confirmed amount beside checked prices where the trip goes."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    country, trip_city = scenario.destination_country, scenario.destination_city
    if country is None:
        return None
    token = resolve_city_token(cities, f"{country.iso2}:{trip_city.slug if trip_city else ''}")
    city = cities.get(token)
    if city is None or city.currency.code != scenario.destination_currency.code:
        return None
    prices = place_prices(city, as_of=as_of)
    return {
        "city": city.city.name,
        "choices": [
            {
                "name": item.name,
                "url": price_check_url(
                    amount=amount,
                    there=city.token,
                    item=item.key,
                    home=scenario.source_currency.code,
                ),
            }
            for item in CHECK_ITEMS
            if item.category in prices
        ],
    }


@login_required
@never_cache
@require_http_methods(["POST"])
def add_confirmed_camera_spend(
    request: HttpRequest,
    scenario_id: int,
) -> HttpResponse:
    """Persist an explicitly confirmed Camera amount through the trip-budget contract."""

    scenario = _owned_budget_scenario(request, scenario_id)
    form = CameraConfirmedSpendForm(request.POST)
    if not form.is_valid():
        messages.error(
            request,
            "This confirmed camera amount is no longer valid. Scan the price again.",
        )
        return redirect("camera_scan_saved_scenario", scenario_id=scenario.pk)

    token = str(form.cleaned_data["confirmed_camera_token"])
    try:
        entry = record_confirmed_camera_spend(
            scenario,
            confirmed_camera_token=token,
        )
    except CameraSpendHandoffError as exc:
        logger.warning(
            "camera_confirmed_spend_rejected",
            extra={
                "scenario_id": scenario.pk,
                "error_code": exc.__class__.__name__,
            },
        )
        messages.error(
            request,
            "This confirmed camera amount could not be added. Scan the price again.",
        )
        return redirect("camera_scan_saved_scenario", scenario_id=scenario.pk)
    except DatabaseError:
        logger.exception(
            "camera_confirmed_spend_persistence_unavailable",
            extra={"scenario_id": scenario.pk},
        )
        messages.error(
            request,
            "Spending is temporarily unavailable. Your budget was not changed.",
        )
        return redirect("saved_scenario_detail", scenario_id=scenario.pk)

    messages.success(
        request,
        (
            _("%(decimal_display_text)s %(code)s added to your spending.")
            % {
                "decimal_display_text": _decimal_display_text(entry.amount),
                "code": scenario.destination_currency.code,
            }
        ),
    )
    return redirect("saved_scenario_detail", scenario_id=scenario.pk)
