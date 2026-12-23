"""One trip's own budget, carried to the same country in another year.

Built only on the time machine: the sum goes back in time at home, crosses the border at that
year's rate and is compared with what the same shopping costs there now.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from apps.culture.money_history import MoneyCountry
from apps.culture.period_photos import PERIOD_PHOTOS
from apps.culture.time_machine import (
    DIRECTION_NOW,
    JourneyView,
    TimeTrip,
    build_journey,
    build_trip,
    journey_years,
)

# Long enough ago to surprise, recent enough for almost every pair.
_LOOK_BACK_YEAR = 1985


@dataclass(frozen=True, slots=True)
class TripInYear:
    trip: TimeTrip
    journey: JourneyView
    first_year: int
    last_year: int
    # The year someone asked for when no rate exists for it.
    missing_year: int | None = None
    # The stated budget at the latest yearly rate both countries have.
    exchanged_now: Decimal = Decimal(0)

    @property
    def reach(self) -> Decimal:
        """How far the budget went there then, compared with the same budget now."""

        return self.journey.exchanged_then_today / self.exchanged_now


def _photo_years(country_code: str) -> list[int]:
    years = []
    for photo in PERIOD_PHOTOS:
        if photo.country_code == country_code and (match := re.search(r"\d{4}", photo.dated)):
            years.append(min(max(int(match.group()), photo.first_year), photo.last_year))
    return years


def suggested_year(home: str, there: str) -> int | None:
    """A year with a street photograph of the destination when one can be reached."""

    years = journey_years(home, there)
    if years is None:
        return None
    first, last = years
    seen = [year for year in _photo_years(there) if first <= year <= last]
    if seen:
        return min(seen, key=lambda year: (abs(year - _LOOK_BACK_YEAR), year))
    return min(max(_LOOK_BACK_YEAR, first), last)


def build_trip_in_year(
    home: MoneyCountry, there: MoneyCountry, *, amount: Decimal, year: int
) -> TripInYear | None:
    """The trip in ``year``, or in the nearest year with a rate. None when the pair has none."""

    years = journey_years(home.iso2, there.iso2)
    if years is None:
        return None
    first, last = years
    # Yearly rates can have a gap, so try the nearest years outwards.
    for candidate in sorted(range(first, last + 1), key=lambda item: (abs(item - year), item)):
        trip = build_trip(home, year=candidate, amount=amount, direction=DIRECTION_NOW)
        journey = build_journey(trip, there)
        if journey is not None:
            # The journey first puts the sum into the prices of its own latest year. A traveller
            # changes the budget they have, so here the stated sum crosses at that year's rate.
            now = amount * journey.exchanged_today / journey.home_today
            return TripInYear(
                trip, journey, first, last, None if candidate == year else year, exchanged_now=now
            )
    return None
