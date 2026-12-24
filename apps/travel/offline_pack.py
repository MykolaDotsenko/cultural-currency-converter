from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, DecimalException, localcontext
from enum import StrEnum
from typing import Protocol

from django.db import DatabaseError
from django.utils import timezone
from django.utils.formats import date_format

from apps.common.country_text import place_label
from apps.culture.price_quality import MAX_PRICE_KINDS
from apps.culture.services import DestinationContext
from apps.culture.services import build_destination_context as build_destination_context_default
from apps.exchange.money_feel import build_money_feel
from apps.exchange.money_feel_presentation import build_head_rule_component
from apps.travel.models import (
    SavedScenario,
    SavedScenarioKind,
    SavedScenarioObservation,
    SavedScenarioObservationKind,
    SavedScenarioSpendEntry,
)
from apps.travel.trip_budget import (
    TripBudgetSummary,
    calculate_trip_budget_summary,
    resolve_trip_budget_reference,
)
from apps.travel.trip_holidays import build_trip_holidays

logger = logging.getLogger("cultural_currency.travel")

OFFLINE_DESTINATION_PACK_VERSION = 1


class OfflineDestinationPackError(ValueError):
    """Raised when a saved scenario cannot produce a trustworthy offline pack."""


class OfflineDestinationContextState(StrEnum):
    AVAILABLE = "available"
    EMPTY = "empty"
    DEGRADED = "degraded"


class OfflineDestinationContextBuilder(Protocol):
    def __call__(
        self,
        *,
        country_code: str,
        converted_amount: Decimal,
        quote_currency: str,
        as_of: date,
        price_limit: int,
        city_slug: str,
    ) -> DestinationContext | None: ...


@dataclass(frozen=True, slots=True)
class OfflineFxReference:
    source_amount: Decimal
    destination_amount: Decimal
    source_currency: str
    destination_currency: str
    rate: Decimal
    effective_date: date
    fetched_at: datetime
    provider_keys: tuple[str, ...]
    stale_when_saved: bool


@dataclass(frozen=True, slots=True)
class OfflineDestinationPack:
    schema_version: int
    generated_at: datetime
    context_as_of: date
    scenario_id: int
    scenario_title: str
    destination_country_code: str
    destination_country_name: str
    destination_city_slug: str
    destination_city_name: str
    travel_start_date: date | None
    travel_end_date: date | None
    duration_days: int | None
    travelers: int
    budget_basis: str
    planning_destination_amount: Decimal | None
    fx_markup_percent: Decimal | None
    source_fixed_fee: Decimal | None
    destination_fixed_fee: Decimal | None
    fx_reference: OfflineFxReference
    trip_budget: TripBudgetSummary
    destination_context: DestinationContext | None
    destination_context_state: OfflineDestinationContextState
    # One rule for the head and three prices to remember, from the same stored rate.
    head_rule: dict[str, object] | None = None
    # Holidays of the stay, or none when the trip has no dates.
    holidays: dict[str, object] | None = None

    @property
    def destination_label(self) -> str:
        if self.destination_city_name:
            return place_label(self.destination_city_name, self.destination_country_name)
        return self.destination_country_name


def build_offline_destination_pack(
    scenario: SavedScenario,
    *,
    as_of: date | None = None,
    generated_at: datetime | None = None,
    destination_context_builder: OfflineDestinationContextBuilder | None = None,
) -> OfflineDestinationPack:
    """Create a self-contained snapshot from saved/account-owned state and reviewed context.

    No live FX call is made. The newest already-stored scenario observation is
    labelled as a stored reference, while Trip Budget Remaining stays anchored
    to the immutable initial observation.
    """

    if scenario.pk is None:
        raise OfflineDestinationPackError("Saved scenario must exist before an offline pack.")
    if scenario.kind != SavedScenarioKind.BUDGET:
        raise OfflineDestinationPackError(
            "Offline packs currently require a saved budget scenario."
        )
    if scenario.destination_country_id is None:
        raise OfflineDestinationPackError("Offline packs require a destination country.")

    selected_date = as_of or timezone.localdate()
    created_at = generated_at or timezone.now()

    initial = (
        scenario.observations.filter(kind=SavedScenarioObservationKind.INITIAL)
        .order_by("recorded_at", "id")
        .first()
    )
    latest = scenario.observations.order_by("-recorded_at", "-id").first()
    if initial is None or latest is None:
        raise OfflineDestinationPackError(
            "Offline packs require the saved scenario's trusted FX observation."
        )

    spend_entries = tuple(scenario.spend_entries.all())
    trip_budget = _trip_budget_summary(
        scenario,
        initial=initial,
        spend_entries=spend_entries,
        as_of=selected_date,
    )

    builder = destination_context_builder or build_destination_context_default
    destination_context: DestinationContext | None
    try:
        destination_context = builder(
            country_code=scenario.destination_country.iso2,
            converted_amount=latest.output_amount,
            quote_currency=scenario.destination_currency.code,
            as_of=selected_date,
            price_limit=MAX_PRICE_KINDS,
            city_slug=scenario.destination_city.slug
            if scenario.destination_city is not None
            else "",
        )
    except (DatabaseError, DecimalException, ValueError) as exc:
        logger.warning(
            "offline_destination_context_unavailable",
            extra={
                "scenario_id": scenario.pk,
                "error_code": exc.__class__.__name__,
            },
        )
        destination_context = None
        destination_state = OfflineDestinationContextState.DEGRADED
    else:
        destination_state = (
            OfflineDestinationContextState.AVAILABLE
            if destination_context is not None and destination_context.has_content
            else OfflineDestinationContextState.EMPTY
        )

    return OfflineDestinationPack(
        schema_version=OFFLINE_DESTINATION_PACK_VERSION,
        generated_at=created_at,
        context_as_of=selected_date,
        scenario_id=scenario.pk,
        scenario_title=scenario.title.strip() or scenario.get_kind_display(),
        destination_country_code=scenario.destination_country.iso2,
        destination_country_name=scenario.destination_country.name,
        destination_city_slug=(
            scenario.destination_city.slug if scenario.destination_city is not None else ""
        ),
        destination_city_name=(
            scenario.destination_city.name if scenario.destination_city is not None else ""
        ),
        travel_start_date=scenario.travel_start_date,
        travel_end_date=scenario.travel_end_date,
        duration_days=scenario.duration_days,
        travelers=scenario.travelers,
        budget_basis=scenario.budget_basis,
        planning_destination_amount=scenario.planning_destination_amount,
        fx_markup_percent=scenario.fx_markup_percent,
        source_fixed_fee=scenario.source_fixed_fee,
        destination_fixed_fee=scenario.destination_fixed_fee,
        fx_reference=_fx_reference(scenario, latest),
        trip_budget=trip_budget,
        destination_context=destination_context,
        destination_context_state=destination_state,
        head_rule=_head_rule(scenario, latest, destination_context),
        holidays=_holidays(scenario, as_of=selected_date),
    )


def _holidays(scenario: SavedScenario, *, as_of: date) -> dict[str, object] | None:
    try:
        return build_trip_holidays(scenario, as_of=as_of)
    except (DatabaseError, ValueError) as exc:
        # The copy is still worth having without them.
        logger.warning(
            "offline_trip_holidays_unavailable",
            extra={"scenario_id": scenario.pk, "error_code": exc.__class__.__name__},
        )
        return None


def _head_rule(
    scenario: SavedScenario,
    observation: SavedScenarioObservation,
    context: DestinationContext | None,
) -> dict[str, object] | None:
    if context is None or not context.prices or observation.rate <= 0:
        return None
    home, local = scenario.source_currency, scenario.destination_currency
    prices = {}
    for price in context.prices:
        if price.currency_code == local.code:
            prices.setdefault(price.category, price)
    feel = build_money_feel(
        prices,
        units_per_home=observation.rate,
        home_minor_units=home.minor_units,
        local_minor_units=local.minor_units,
        pair_key=str(scenario.pk),
    )
    component = build_head_rule_component(
        feel,
        home_code=home.code,
        local_code=local.code,
        rate_date=date_format(observation.effective_date, "SHORT_DATE_FORMAT"),
    )
    return component if component["anchors"] else None


def _fx_reference(
    scenario: SavedScenario,
    observation: SavedScenarioObservation,
) -> OfflineFxReference:
    return OfflineFxReference(
        source_amount=observation.input_amount,
        destination_amount=observation.output_amount,
        source_currency=scenario.source_currency.code,
        destination_currency=scenario.destination_currency.code,
        rate=observation.rate,
        effective_date=observation.effective_date,
        fetched_at=observation.fetched_at,
        provider_keys=tuple(str(key) for key in observation.provider_keys),
        stale_when_saved=observation.stale,
    )


def _trip_budget_summary(
    scenario: SavedScenario,
    *,
    initial: SavedScenarioObservation,
    spend_entries: tuple[SavedScenarioSpendEntry, ...],
    as_of: date,
) -> TripBudgetSummary:
    with localcontext() as context:
        context.prec = 64
        confirmed_spend = sum((entry.amount for entry in spend_entries), Decimal("0"))

    try:
        reference_budget = resolve_trip_budget_reference(
            budget_basis=scenario.budget_basis,
            initial_destination_amount=initial.output_amount,
            planning_destination_amount=scenario.planning_destination_amount,
        )
        return calculate_trip_budget_summary(
            reference_budget=reference_budget,
            confirmed_spend=confirmed_spend,
            duration_days=scenario.duration_days,
            travel_start_date=scenario.travel_start_date,
            travel_end_date=scenario.travel_end_date,
            as_of=as_of,
        )
    except ValueError as exc:
        raise OfflineDestinationPackError(
            "Saved trip budget state is not valid for an offline pack."
        ) from exc
