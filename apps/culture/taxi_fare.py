"""Work out one comparable taxi ride from the parts of an official tariff.

Cities publish a start fee, a price per kilometre and a price for time, not the price of a ride.
The ride is the same everywhere: five kilometres on a weekday in the daytime, ten minutes long.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

RIDE_METRES = 5000
RIDE_MINUTES = 10


class TaxiTariffError(ValueError):
    """Raised when the parts of a tariff cannot describe a ride."""


@dataclass(frozen=True, slots=True)
class TaxiTariff:
    flag_fall: Decimal
    included_metres: Decimal = Decimal(0)
    per_km: Decimal | None = None
    # The first kilometres may cost more than the rest of the ride.
    later_per_km: Decimal | None = None
    later_from_metres: int | None = None
    # Meters that count in jumps, such as 100 yen for every 255 metres begun.
    step_metres: Decimal | None = None
    step_amount: Decimal | None = None
    # Only a tariff that always charges time beside distance. A rate for standing still is left out.
    per_minute: Decimal = Decimal(0)
    extra: Decimal = Decimal(0)
    minimum: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        stepped = self.step_metres is not None and self.step_amount is not None
        if (self.step_metres is None) != (self.step_amount is None):
            raise TaxiTariffError("A step needs both its length and its price.")
        if stepped == (self.per_km is not None):
            raise TaxiTariffError("A tariff counts by the kilometre or in steps.")
        if (self.later_per_km is None) != (self.later_from_metres is None) or (
            self.later_per_km is not None and stepped
        ):
            raise TaxiTariffError("A later rate needs its distance and a price per kilometre.")
        if (
            self.included_metres < 0
            or min(self.flag_fall, self.per_minute, self.extra, self.minimum) < 0
        ):
            raise TaxiTariffError("The parts of a tariff cannot be negative.")
        if (self.per_km or self.step_amount or 0) <= 0 or (stepped and self.step_metres <= 0):
            raise TaxiTariffError("Distance must have a price.")


def ride_fare(tariff: TaxiTariff, *, minor_units: int) -> Decimal:
    metres = max(RIDE_METRES - tariff.included_metres, Decimal(0))
    if tariff.per_km is not None:
        later = Decimal(max(RIDE_METRES - (tariff.later_from_metres or RIDE_METRES), 0))
        distance = (
            (metres - later) * tariff.per_km + later * (tariff.later_per_km or Decimal(0))
        ) / 1000
    else:
        steps = (metres / tariff.step_metres).to_integral_value(rounding=ROUND_CEILING)
        distance = steps * tariff.step_amount
    fare = tariff.flag_fall + distance + tariff.per_minute * RIDE_MINUTES + tariff.extra
    fare = max(fare, tariff.minimum)
    return fare.quantize(Decimal(1).scaleb(-minor_units), rounding=ROUND_HALF_UP)
