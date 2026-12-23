from __future__ import annotations

from decimal import Decimal

import pytest

from apps.culture.taxi_fare import TaxiTariff, TaxiTariffError, ride_fare


def test_distance_after_the_included_part_is_charged_by_the_kilometre():
    tariff = TaxiTariff(
        flag_fall=Decimal("4.00"),
        included_metres=Decimal(1000),
        per_km=Decimal("2.50"),
        extra=Decimal("1"),
    )

    assert ride_fare(tariff, minor_units=2) == Decimal("15.00")


def test_a_step_that_has_begun_is_charged_in_full():
    tariff = TaxiTariff(
        flag_fall=Decimal(500),
        included_metres=Decimal(1096),
        step_metres=Decimal(255),
        step_amount=Decimal(100),
    )

    # 3904 metres are 15.3 steps, so sixteen are paid.
    assert ride_fare(tariff, minor_units=0) == Decimal(2100)


def test_time_that_always_runs_is_added_for_ten_minutes():
    tariff = TaxiTariff(
        flag_fall=Decimal("5.90"), per_km=Decimal("1.20"), per_minute=Decimal("0.95")
    )

    assert ride_fare(tariff, minor_units=2) == Decimal("21.40")


def test_a_ride_inside_the_included_distance_costs_the_start_fee():
    tariff = TaxiTariff(flag_fall=Decimal(9), included_metres=Decimal(6000), per_km=Decimal(3))

    assert ride_fare(tariff, minor_units=2) == Decimal("9.00")


def test_a_cheaper_rate_after_the_first_kilometres_is_used_for_the_rest():
    tariff = TaxiTariff(
        flag_fall=Decimal("4.30"),
        per_km=Decimal("2.80"),
        later_per_km=Decimal("2.60"),
        later_from_metres=3000,
    )

    assert ride_fare(tariff, minor_units=2) == Decimal("17.90")


def test_a_short_ride_costs_at_least_the_minimum():
    tariff = TaxiTariff(flag_fall=Decimal(1), per_km=Decimal(1), minimum=Decimal("14.40"))

    assert ride_fare(tariff, minor_units=2) == Decimal("14.40")


@pytest.mark.parametrize(
    "parts",
    [
        {},
        {"per_km": Decimal(1), "step_metres": Decimal(100), "step_amount": Decimal(1)},
        {"step_metres": Decimal(100)},
        {"per_km": Decimal(0)},
        {"per_km": Decimal(1), "extra": Decimal(-1)},
        {"per_km": Decimal(1), "later_per_km": Decimal(1)},
        {"per_km": Decimal(1), "included_metres": Decimal(-1)},
    ],
)
def test_parts_that_describe_no_ride_are_refused(parts):
    with pytest.raises(TaxiTariffError):
        TaxiTariff(flag_fall=Decimal(1), **parts)
