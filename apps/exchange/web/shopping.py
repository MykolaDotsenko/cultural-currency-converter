from __future__ import annotations

import logging
from collections.abc import Callable

from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_http_methods

from apps.common.country_text import local_name
from apps.common.number_text import group_thousands
from apps.countries.scene_presentation import place_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.domain import FxDomainError
from apps.exchange.forms import ShoppingCalculationForm, destination_reference
from apps.exchange.open_prices_context import lookup_public_price_observations
from apps.exchange.product_context import (
    ProductContextTokenError,
    build_product_context_token,
    load_product_context_token,
    lookup_product_identity_cached,
)
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion
from apps.exchange.shopping import (
    SHOPPING_UNKNOWN_COSTS,
    ShoppingCalculationError,
    calculate_shopping_estimate,
)
from apps.exchange.shopping_snapshot import build_shopping_context_snapshot_token
from apps.exchange.web.place_preview import SHOP_COUNTRIES, describe_place, suggested_places
from apps.travel.models import SavedScenario, SavedScenarioKind
from integrations.price_data import (
    OpenPricesRateLimited,
    OpenPricesSourceError,
    PublicPriceObservation,
)
from integrations.product_data import (
    ProductDataSourceError,
    ProductIdentity,
    ProductNotFound,
    ProductSourceRateLimited,
)

logger = logging.getLogger("cultural_currency.exchange")

# What the calculation names for other programs, said to a person.
_UNKNOWN_COST_WORDS = dict(
    zip(
        SHOPPING_UNKNOWN_COSTS,
        (
            gettext_lazy("Import duty, if your country charges it"),
            gettext_lazy("Sales tax or VAT the shop has not shown"),
            gettext_lazy("Card, bank or shop fees you did not enter"),
        ),
        strict=True,
    )
)


def _money_text(value, *, minor_units: int) -> str:
    return group_thousands(f"{value:.{minor_units}f}")


def _product_component(identity: ProductIdentity) -> dict[str, object]:
    return {
        "barcode": identity.barcode,
        "name": identity.product_name,
        "brands": ", ".join(identity.brands),
        "quantity": identity.quantity,
        "categories": identity.categories,
        "source_name": identity.source_name,
        "source_url": identity.source_url,
        "retrieved_at": date_format(identity.retrieved_at, "SHORT_DATE_FORMAT"),
    }


def _public_price_sample_summary(
    observations: tuple[PublicPriceObservation, ...],
) -> dict[str, object] | None:
    """Bounded evidence summary, without averages or currency normalization."""
    if not observations:
        return None

    places = {(item.country_code, item.location_label) for item in observations}
    currencies = {item.currency for item in observations}
    return {
        "count": len(observations),
        "place_count": len(places),
        "mixed_currencies": len(currencies) > 1,
    }


def _public_price_component(item: PublicPriceObservation) -> dict[str, object]:
    return {
        "amount": format(item.amount, "f"),
        "currency": item.currency,
        "observed_at": date_format(item.observed_at, "SHORT_DATE_FORMAT"),
        "country_code": item.country_code,
        "location": item.location_label,
        "discounted": item.discounted,
        "source_url": item.source_url,
        "proof_id": item.proof_id,
    }


def _extra_costs_open(form: ShoppingCalculationForm) -> bool:
    """Keep the optional costs in sight once somebody has used them or must correct them."""

    names = ("known_fees", "fx_markup_percent")
    if any(form[name].errors for name in names):
        return True
    return any(str(form[name].value() or "0").strip("0.,") for name in names)


@require_http_methods(["GET", "POST"])
def shopping_calculation_view(
    request: HttpRequest,
    *,
    latest_gateway_factory: Callable[[], LatestQuoteGateway],
) -> HttpResponse:
    """Calculate one explicit foreign-purchase estimate through canonical FX."""

    places = destination_reference()
    initial = None
    if request.method == "GET":
        initial = {
            key: str(request.GET.get(key) or "").strip()
            for key in (
                "purchase_country",
                "purchase_currency",
                "home_currency",
                "item_price",
                "shipping",
                "known_fees",
                "fx_markup_percent",
            )
            if request.GET.get(key) is not None
        }
        country = initial.get("purchase_country", "")
        place = describe_place(country, places) if country else None
        if place is not None:
            initial.setdefault("purchase_currency", place["currency_code"])
    form = ShoppingCalculationForm(
        request.POST if request.method == "POST" else None,
        initial=initial,
    )
    component = None
    matching_saved_trips: tuple[dict[str, object], ...] = ()
    error = None
    status = 200
    product_identity = None
    product_token = ""
    product_lookup_message = None
    public_prices: tuple[PublicPriceObservation, ...] = ()
    public_prices_checked = False
    public_prices_message = None

    if request.method == "GET" and request.GET.get("barcode") is not None:
        barcode = str(request.GET.get("barcode") or "").strip()
        try:
            product_identity = lookup_product_identity_cached(barcode)
        except ValueError:
            product_lookup_message = {
                "tone": "error",
                "title": _("Check the barcode."),
                "detail": _("Enter 7–14 barcode digits, not all zeroes. Spaces are ignored."),
            }
        except ProductNotFound:
            product_lookup_message = {
                "tone": "neutral",
                "title": _("Product not found in Open Food Facts."),
                "detail": (
                    _(
                        "You can still enter the shelf price manually. "
                        "Product identity never controls the Shopping calculation."
                    )
                ),
            }
        except ProductSourceRateLimited:
            product_lookup_message = {
                "tone": "neutral",
                "title": _("Product lookup is temporarily busy."),
                "detail": _("The Shopping calculator still works with a manually entered price."),
            }
        except ProductDataSourceError as exc:
            logger.warning(
                "shopping_product_lookup_unavailable",
                extra={"error_code": exc.__class__.__name__},
            )
            product_lookup_message = {
                "tone": "neutral",
                "title": _("Product context is temporarily unavailable."),
                "detail": _("The Shopping calculator still works with a manually entered price."),
            }
        else:
            product_token = build_product_context_token(product_identity)

    if (
        request.method == "GET"
        and product_identity is not None
        and request.GET.get("show_prices") == "1"
    ):
        public_prices_checked = True
        try:
            public_prices = lookup_public_price_observations(product_identity.barcode)
        except OpenPricesRateLimited:
            public_prices_message = _(
                "Community price lookup is busy. The Shopping calculator is still available."
            )
        except OpenPricesSourceError as exc:
            logger.warning(
                "shopping_open_prices_lookup_unavailable",
                extra={"error_code": exc.__class__.__name__},
            )
            public_prices_message = _(
                "Community price observations are unavailable. Enter your own shelf price below."
            )

    if request.method == "POST":
        submitted_product_token = str(request.POST.get("product_context_token") or "")
        if submitted_product_token:
            try:
                product_identity = load_product_context_token(submitted_product_token)
            except ProductContextTokenError:
                product_lookup_message = {
                    "tone": "neutral",
                    "title": _("Saved product context expired."),
                    "detail": (
                        _(
                            "The product label was removed, but your explicit price and "
                            "Shopping calculation are unchanged."
                        )
                    ),
                }
            else:
                product_token = submitted_product_token

    if request.method == "POST" and form.is_valid():
        assumptions = form.cleaned_data["shopping_assumptions"]
        purchase_currency = form.cleaned_data["purchase_currency_object"]
        home_currency = form.cleaned_data["home_currency_object"]
        purchase_country = form.cleaned_data.get("purchase_country_object")

        try:
            conversion = quote_conversion(
                amount=assumptions.purchase_total,
                base_currency=purchase_currency.code,
                quote_currency=home_currency.code,
                quote_minor_units=home_currency.minor_units,
                gateway=latest_gateway_factory(),
            )
            estimate = calculate_shopping_estimate(
                conversion=conversion,
                assumptions=assumptions,
                home_minor_units=home_currency.minor_units,
            )
        except FxProviderError as exc:
            logger.warning(
                "shopping_fx_unavailable",
                extra={"error_code": exc.__class__.__name__},
            )
            status = 503
            error = {
                "title": _("Shopping reference rate is temporarily unavailable."),
                "detail": (
                    _(
                        "Your purchase assumptions are still visible below. "
                        "Try the reference-rate calculation again in a moment."
                    )
                ),
            }
        except (FxDomainError, ShoppingCalculationError) as exc:
            logger.warning(
                "shopping_calculation_rejected",
                extra={"error_code": exc.__class__.__name__},
            )
            form.add_error(None, str(exc))
            status = 422
        else:
            component = {
                "save_token": build_shopping_context_snapshot_token(
                    conversion=conversion,
                    assumptions=assumptions,
                    purchase_country_code=(
                        purchase_country.iso2 if purchase_country is not None else ""
                    ),
                ),
                "purchase_country_code": purchase_country.iso2 if purchase_country else "",
                "purchase_country_name": purchase_country.name if purchase_country else "",
                "theme": country_theme_key(purchase_country.iso2) if purchase_country else "",
                "scene": place_scene_component(purchase_country.iso2, "")
                if purchase_country
                else None,
                "has_markup": assumptions.fx_markup_percent > 0,
                "purchase_currency": purchase_currency.code,
                "home_currency": home_currency.code,
                "item_price": _money_text(
                    assumptions.item_price,
                    minor_units=purchase_currency.minor_units,
                ),
                "shipping": _money_text(
                    assumptions.shipping,
                    minor_units=purchase_currency.minor_units,
                ),
                "known_fees": _money_text(
                    assumptions.known_fees,
                    minor_units=purchase_currency.minor_units,
                ),
                "purchase_total": _money_text(
                    assumptions.purchase_total,
                    minor_units=purchase_currency.minor_units,
                ),
                "reference_home_cost": _money_text(
                    estimate.reference_home_cost,
                    minor_units=home_currency.minor_units,
                ),
                "estimated_home_cost": _money_text(
                    estimate.estimated_home_cost,
                    minor_units=home_currency.minor_units,
                ),
                "fx_markup_percent": format(assumptions.fx_markup_percent, "f"),
                "fx_markup_cost": _money_text(
                    estimate.fx_markup_cost,
                    minor_units=home_currency.minor_units,
                ),
                "effective_date": date_format(conversion.quote.effective_date, "SHORT_DATE_FORMAT"),
                "providers": (
                    ", ".join(key.upper() for key in conversion.quote.provider_keys)
                    or _("Provider attribution unavailable")
                ),
                "stale": conversion.stale,
                "unknown_costs": tuple(
                    _UNKNOWN_COST_WORDS[cost] for cost in estimate.unknown_costs
                ),
                "product": (
                    _product_component(product_identity) if product_identity is not None else None
                ),
            }

            # Optional opt-in review: no expense is written by the Shopping result.
            # This query is owner-scoped and never runs for idle/anonymous requests.
            if request.user.is_authenticated and purchase_country is not None:
                try:
                    matches = SavedScenario.objects.filter(
                        user=request.user,
                        kind=SavedScenarioKind.BUDGET,
                        destination_currency=purchase_currency,
                        destination_country=purchase_country,
                    ).order_by("-updated_at", "-id")[:3]
                    matching_saved_trips = tuple(
                        {
                            "title": item.title
                            or _("%(name)s saved budget")
                            % {"name": local_name(purchase_country.name)},
                            "review_url": reverse("review_shopping_spend", args=(item.pk,)),
                        }
                        for item in matches
                    )
                except DatabaseError as exc:
                    logger.warning(
                        "shopping_trip_handoff_lookup_unavailable",
                        extra={"error_code": exc.__class__.__name__},
                    )

    elif request.method == "POST":
        status = 422

    response = render(
        request,
        "pages/shopping.html",
        {
            "place": describe_place(str(form["purchase_country"].value() or ""), places),
            "suggested_places": suggested_places(places, SHOP_COUNTRIES),
            "shopping_picks": True,
            "extra_costs_open": _extra_costs_open(form),
            "form": form,
            "shopping": component,
            "matching_saved_trips": matching_saved_trips,
            "shopping_error": error,
            "reference_data_ready": form.reference_data_ready,
            "product_context": (
                _product_component(product_identity) if product_identity is not None else None
            ),
            "product_context_token": product_token,
            "product_lookup_message": product_lookup_message,
            "public_prices": tuple(_public_price_component(x) for x in public_prices),
            "public_price_sample": _public_price_sample_summary(public_prices),
            "public_prices_checked": public_prices_checked,
            "public_prices_message": public_prices_message,
        },
        status=status,
    )
    if request.user.is_authenticated and component is not None:
        # Authenticated trip names/ids must never enter a shared cache.
        patch_cache_control(response, private=True, no_store=True)
        patch_vary_headers(response, (_("Cookie"),))
    return response
