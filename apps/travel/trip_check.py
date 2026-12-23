"""What changed since a trip was saved. Reads stored rows only and writes nothing."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from apps.countries.models import City, Country
from apps.culture.models import PublicHolidayObservation, TypicalPrice
from apps.culture.services import (
    TypicalPriceContext,
    current_reviewed_prices,
    select_typical_prices,
)
from apps.travel.models import SavedScenario, SavedScenarioKind, SavedScenarioObservation
from apps.travel.scenario_comparison import (
    ScenarioObservationComparison,
    compare_scenario_observations,
)
from apps.travel.trip_budget import (
    TripBudgetSummary,
    calculate_trip_budget_summary,
    resolve_trip_budget_reference,
)

# Rates come out on working days, so a Friday rate is still the newest one on Monday.
RATE_GOOD_FOR = timedelta(days=3)
# A smaller move changes no plan. The page still names it, among the things that stayed.
RATE_NOTICE_PERCENT = Decimal("1")


@dataclass(frozen=True, slots=True)
class RateReview:
    initial: SavedScenarioObservation
    latest: SavedScenarioObservation
    comparison: ScenarioObservationComparison | None
    needs_check: bool

    @property
    def moved(self) -> bool:
        return (
            self.comparison is not None
            and abs(self.comparison.rate_difference_percent) >= RATE_NOTICE_PERCENT
        )


@dataclass(frozen=True, slots=True)
class PriceChange:
    now: TypicalPriceContext
    before_low: Decimal
    before_high: Decimal | None


@dataclass(frozen=True, slots=True)
class PriceReview:
    current: tuple[TypicalPriceContext, ...]
    changed: tuple[PriceChange, ...]
    # Checked only after the trip was saved, so there is no earlier figure to set beside them.
    added: tuple[TypicalPriceContext, ...]

    @property
    def same_count(self) -> int:
        return len(self.current) - len(self.changed) - len(self.added)


@dataclass(frozen=True, slots=True)
class DayMoney:
    per_person: Decimal
    total: Decimal
    days: int
    travelers: int


def review_rate(
    observations: Iterable[SavedScenarioObservation], *, as_of: date
) -> RateReview | None:
    ordered = sorted(observations, key=lambda item: (item.recorded_at, item.pk))
    if not ordered:
        return None
    initial, latest = ordered[0], ordered[-1]
    return RateReview(
        initial=initial,
        latest=latest,
        comparison=(
            compare_scenario_observations(initial, latest) if initial.pk != latest.pk else None
        ),
        needs_check=latest.stale or as_of - latest.effective_date > RATE_GOOD_FOR,
    )


def review_prices(
    *, country: Country, city: City | None, currency_code: str, saved_at: datetime, as_of: date
) -> PriceReview:
    """Set each current price beside the newest one that was already checked at saving."""

    current = select_typical_prices(
        country=country,
        city=city,
        currency_code=currency_code,
        converted_amount=Decimal(0),
        as_of=as_of,
        limit=6,
    )
    # The newest row wins, because later ones overwrite earlier ones here.
    known: dict[tuple[str, str, str], TypicalPrice] = {
        (row.category, row.label, row.city_ref.slug if row.city_ref else ""): row
        for row in current_reviewed_prices(as_of=as_of)
        .filter(country=country, currency__code=currency_code, verified_at__lte=saved_at)
        .order_by("observed_at", "pk")
    }
    changed, added = [], []
    for price in current:
        before = known.get((price.category, price.label, price.city_slug))
        if before is None:
            added.append(price)
        elif (before.amount_low, before.amount_high) != (price.amount_low, price.amount_high):
            changed.append(
                PriceChange(now=price, before_low=before.amount_low, before_high=before.amount_high)
            )
    return PriceReview(current=current, changed=tuple(changed), added=tuple(added))


def day_money(
    scenario: SavedScenario, rate: RateReview | None, *, spent: Decimal, as_of: date
) -> DayMoney | None:
    """The money for one person and one day, or nothing when the trip has no length."""

    if rate is None:
        return None
    is_budget = scenario.kind == SavedScenarioKind.BUDGET
    start = scenario.travel_start_date
    summary: TripBudgetSummary = calculate_trip_budget_summary(
        # A budget keeps the rate it was saved with. A plain trip follows the newest one.
        reference_budget=(
            resolve_trip_budget_reference(
                budget_basis=scenario.budget_basis,
                initial_destination_amount=rate.initial.output_amount,
                planning_destination_amount=scenario.planning_destination_amount,
            )
            if is_budget
            else rate.latest.output_amount
        ),
        confirmed_spend=spent if is_budget else Decimal(0),
        duration_days=scenario.duration_days,
        travel_start_date=start,
        travel_end_date=scenario.travel_end_date,
        # Spending is unknown for a plain trip, so its sum is always shared over all the days.
        as_of=as_of if is_budget or start is None else min(as_of, start),
    )
    if summary.remaining_per_day is None or summary.days is None or summary.remaining <= 0:
        return None
    return DayMoney(
        per_person=summary.remaining_per_day / scenario.travelers,
        total=summary.remaining,
        days=summary.days,
        travelers=scenario.travelers,
    )


def has_holiday_list(country: Country, *, years: Iterable[int]) -> bool:
    """Whether every year of the trip has a published list, so that silence means no holiday."""

    listed = set(
        PublicHolidayObservation.objects.filter(
            country=country, is_published=True, date__year__in=(wanted := set(years))
        ).values_list("date__year", flat=True)
    )
    return wanted <= listed
