from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Never
from urllib.parse import urlencode

from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from apps.accounts.ai_preferences import explanation_preferences
from apps.accounts.preferences import home_currency_code
from apps.common.country_text import local_name
from apps.culture.services import DestinationContext
from apps.exchange.application import ConverterSubmissionCommand, run_converter_submission
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.comparison import (
    DestinationComparisonError,
    compare_destinations,
)
from apps.exchange.comparison_presentation import build_destination_comparison_component
from apps.exchange.comparison_snapshot import build_saved_comparison_token
from apps.exchange.forms import DestinationComparisonForm
from apps.exchange.places_share_snapshot import PlaceToShare
from apps.exchange.web.place_preview import describe_place
from apps.exchange.web.places_share import places_share_url
from apps.measurement.counting import note
from apps.measurement.models import Event

LatestGatewayFactory = Callable[[], LatestQuoteGateway]

logger = logging.getLogger("cultural_currency.exchange")


def _comparison_category_fields(form: DestinationComparisonForm):
    return tuple(
        form[form.units_field_name(category)]
        for category in form.comparison_categories
        if form.units_field_name(category) in form.fields
    )


_COMPARISON_REOPEN_FIELDS = (
    "amount",
    "source_currency",
    "left_destination",
    "right_destination",
    "duration_days",
    "travelers",
    "units_coffee",
    "units_casual_meal",
    "units_burger",
    "units_transit",
)


def _comparison_initial_from_query(request: HttpRequest) -> dict[str, str] | None:
    initial = {
        field_name: str(request.GET.get(field_name) or "").strip()
        for field_name in _COMPARISON_REOPEN_FIELDS
        if str(request.GET.get(field_name) or "").strip()
    }
    units = [name for name in _COMPARISON_REOPEN_FIELDS if name.startswith("units_")]
    if any(name in initial for name in units):
        # A kept day holds only what the person counted, so nothing joins it on the way back.
        initial = {**dict.fromkeys(units, ""), **initial}
    return initial or None


def _comparison_reopen_params(
    form: DestinationComparisonForm,
    cleaned: dict[str, object],
) -> dict[str, str]:
    params = {
        "amount": str(cleaned["amount"]).strip(),
        "source_currency": str(cleaned["source_currency"]),
        "left_destination": str(cleaned["left_destination"]),
        "right_destination": str(cleaned["right_destination"]),
        "duration_days": str(cleaned["duration_days"]),
        "travelers": str(cleaned["travelers"]),
    }
    for category in form.comparison_categories:
        field_name = form.units_field_name(category)
        value = cleaned.get(field_name)
        if value is not None:
            params[field_name] = format(value, "f")
    return params


def _comparison_url(params: dict[str, str]) -> str:
    return f"{reverse('destination_comparison')}?{urlencode(params)}"


def _city_example(
    form: DestinationComparisonForm,
    params: dict[str, str],
    field_name: str,
    context: DestinationContext | None,
) -> dict[str, str] | None:
    """Offer the city behind a country's prices, because one city never stands for the country."""

    if context is None or context.city_slug:
        return None
    choices = {
        token: label
        for _group, options in form.fields[field_name].choices
        if isinstance(options, (list, tuple))
        for token, label in options
    }
    for price in context.prices:
        token = f"{context.country_code}:{price.city_slug}"
        if price.city_slug and token in choices:
            return {
                "name": choices[token].split(",")[0],
                "url": _comparison_url({**params, field_name: token}),
            }
    return None


def _historical_gateway_not_allowed() -> Never:
    raise AssertionError("Destination comparison must never request a historical quote.")


def _provider_error(side_name: str) -> dict[str, str]:
    return {
        "title": _("%(side_name)s reference rate is unavailable")
        % {"side_name": local_name(side_name)},
        "detail": (
            _(
                "The comparison needs two trusted current conversions. "
                "Nothing has been inferred for the unavailable side; try again shortly."
            )
        ),
    }


@require_http_methods(["GET", "POST"])
def destination_comparison_view(
    request: HttpRequest,
    *,
    latest_gateway_factory: LatestGatewayFactory,
) -> HttpResponse:
    """Compare one source budget across two explicit current destination scopes."""

    ai_preferences = explanation_preferences(request.user)
    initial = _comparison_initial_from_query(request) if request.method == "GET" else None
    if request.method == "GET" and request.user.is_authenticated:
        try:
            preferred_source_currency = home_currency_code(request.user)
        except DatabaseError as exc:
            logger.warning(
                "Home currency preference lookup failed",
                extra={"error_code": exc.__class__.__name__},
            )
        else:
            if preferred_source_currency:
                initial = dict(initial or {})
                initial.setdefault("source_currency", preferred_source_currency)
    form = DestinationComparisonForm(
        request.POST if request.method == "POST" else None,
        initial=initial,
    )
    comparison_component = None
    comparison_error = None
    comparison_save_token = ""
    comparison_reopen_url = ""
    share_url = ""
    status = 200

    if request.method == "POST":
        if not form.is_valid():
            status = 422
        else:
            cleaned = form.cleaned_data
            shared_gateway = latest_gateway_factory()

            def shared_gateway_factory() -> LatestQuoteGateway:
                return shared_gateway

            context_as_of = timezone.localdate()

            left_submission = run_converter_submission(
                ConverterSubmissionCommand(
                    amount=cleaned["amount_decimal"],
                    source_country="",
                    source_currency=cleaned["source_currency"],
                    destination_country=cleaned["left_destination_country"],
                    destination_currency=cleaned["left_destination_currency"],
                    destination_city_slug=cleaned["left_destination_city_slug"],
                    for_planning=True,
                ),
                latest_gateway_factory=shared_gateway_factory,
                historical_gateway_factory=_historical_gateway_not_allowed,
                context_as_of=context_as_of,
            )
            if left_submission.error is not None or left_submission.planning_context is None:
                comparison_error = _provider_error(_("Destination A"))
                status = 503
            else:
                right_submission = run_converter_submission(
                    ConverterSubmissionCommand(
                        amount=cleaned["amount_decimal"],
                        source_country="",
                        source_currency=cleaned["source_currency"],
                        destination_country=cleaned["right_destination_country"],
                        destination_currency=cleaned["right_destination_currency"],
                        destination_city_slug=cleaned["right_destination_city_slug"],
                        for_planning=True,
                    ),
                    latest_gateway_factory=shared_gateway_factory,
                    historical_gateway_factory=_historical_gateway_not_allowed,
                    context_as_of=context_as_of,
                )
                if right_submission.error is not None or right_submission.planning_context is None:
                    comparison_error = _provider_error(_("Destination B"))
                    status = 503
                else:
                    try:
                        comparison = compare_destinations(
                            left_submission.planning_context,
                            right_submission.planning_context,
                            assumptions=cleaned["budget_assumptions"],
                            left_minor_units=cleaned["left_destination_minor_units"],
                            right_minor_units=cleaned["right_destination_minor_units"],
                        )
                    except DestinationComparisonError as exc:
                        comparison_error = {
                            "title": _("These destinations cannot be compared yet"),
                            "detail": str(exc),
                        }
                        status = 422
                    else:
                        # Every checked price: a short list would call a known one missing.
                        left_context = left_submission.planning_context.destination_context
                        right_context = right_submission.planning_context.destination_context
                        comparison_component = build_destination_comparison_component(
                            comparison,
                            left_destination_name=cleaned["left_destination_name"],
                            right_destination_name=cleaned["right_destination_name"],
                            source_minor_units=cleaned["source_minor_units"],
                            left_minor_units=cleaned["left_destination_minor_units"],
                            right_minor_units=cleaned["right_destination_minor_units"],
                            left_context=left_context,
                            right_context=right_context,
                            ai_locale=ai_preferences.locale,
                            ai_focus_instruction_suffix=ai_preferences.focus_instruction_suffix,
                        )
                        note(request, Event.COMPARISON)
                        comparison_save_token = build_saved_comparison_token(
                            source_amount=cleaned["amount_decimal"],
                            source_currency_code=cleaned["source_currency"],
                            left_destination=cleaned["left_destination"],
                            right_destination=cleaned["right_destination"],
                            assumptions=cleaned["budget_assumptions"],
                        )
                        share_url = places_share_url(
                            [
                                PlaceToShare(
                                    token=cleaned[f"{side}_destination"],
                                    name=cleaned[f"{side}_destination_name"],
                                    minor_units=cleaned[f"{side}_destination_minor_units"],
                                    conversion=submission.money_context.conversion,
                                    context=submission.money_context.destination_context,
                                )
                                for side, submission in (
                                    ("left", left_submission),
                                    ("right", right_submission),
                                )
                            ],
                            source_minor_units=cleaned["source_minor_units"],
                        )
                        reopen_params = _comparison_reopen_params(form, cleaned)
                        comparison_reopen_url = _comparison_url(reopen_params)
                        for side, context in (("left", left_context), ("right", right_context)):
                            comparison_component[side]["city_example"] = _city_example(
                                form, reopen_params, f"{side}_destination", context
                            )

    return render(
        request,
        "pages/destination_comparison.html",
        {
            "form": form,
            "comparison_category_fields": _comparison_category_fields(form),
            "left_place": describe_place(str(form["left_destination"].value() or ""), form.places),
            "right_place": describe_place(
                str(form["right_destination"].value() or ""), form.places
            ),
            "comparison": comparison_component,
            "comparison_error": comparison_error,
            "comparison_save_token": comparison_save_token,
            "comparison_reopen_url": comparison_reopen_url,
            "places_share_url": share_url,
            "reference_data_ready": form.reference_data_ready,
        },
        status=status,
    )
