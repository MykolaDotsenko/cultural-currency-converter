"""Turn daily counts into the few numbers a decision needs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Sum

from apps.measurement.models import DailyCount, Event

PERIODS = (7, 28, 90)
# Below this a percentage says more about chance than about people.
ENOUGH_TO_DIVIDE = 20

_RETURNS = (Event.TRIP_BEFORE, Event.TRIP_DURING, Event.TRIP_AGAIN)
_SAVES = (Event.TRIP_SAVED, Event.TRIP_KEPT)


@dataclass(frozen=True, slots=True)
class Ratio:
    """`per_hundred` is None while there is too little to divide."""

    per_hundred: int | None
    part: int
    whole: int


@dataclass(frozen=True, slots=True)
class Report:
    start: date
    end: date
    totals: Mapping[Event, int]
    before: Mapping[Event, int]
    visits: tuple[tuple[date, int], ...]
    activation: Ratio
    saving: Ratio
    trip_return: Ratio

    @property
    def empty(self) -> bool:
        return not any(self.totals.values())


def _ratio(part: int, whole: int) -> Ratio:
    enough = whole >= ENOUGH_TO_DIVIDE
    return Ratio(round(100 * part / whole) if enough else None, part, whole)


def _totals(start: date, end: date) -> dict[Event, int]:
    rows = (
        DailyCount.objects.filter(day__range=(start, end))
        .order_by()
        .values_list("event")
        .annotate(sum=Sum("total"))
    )
    found = dict(rows)
    return {event: found.get(event.value, 0) for event in Event}


def build_report(*, today: date, days: int) -> Report:
    start = today - timedelta(days=days - 1)
    totals = _totals(start, today)
    per_day = dict(
        DailyCount.objects.filter(day__range=(start, today), event=Event.VISIT).values_list(
            "day", "total"
        )
    )
    every_day = (start + timedelta(days=offset) for offset in range(days))
    return Report(
        start=start,
        end=today,
        totals=totals,
        before=_totals(start - timedelta(days=days), start - timedelta(days=1)),
        visits=tuple((day, per_day.get(day, 0)) for day in every_day),
        activation=_ratio(totals[Event.FIRST_CONVERSION], totals[Event.VISIT]),
        saving=_ratio(sum(totals[event] for event in _SAVES), totals[Event.FIRST_CONVERSION]),
        trip_return=_ratio(sum(totals[event] for event in _RETURNS), totals[Event.TRIP_SAVED]),
    )
