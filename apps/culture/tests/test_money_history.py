from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

import pytest

from apps.culture.money_history import MONEY_COUNTRIES, load_money_history
from apps.culture.period_photos import period_photo
from apps.culture.time_machine import (
    DIRECTION_NOW,
    DIRECTION_THEN,
    build_burger_view,
    build_income_view,
    build_journey,
    build_trip,
    daily_trip,
    estimate_text,
    friend_trip,
    income_time_text,
    journey_years,
    ratio_text,
    rounded,
    sample_amount,
    shilling_text,
    year_change,
    year_range,
)
from apps.culture.time_machine_chart import CHART_SIZES, build_price_line


def _trip(iso2: str, year: int, amount: str, direction: str = DIRECTION_THEN):
    return build_trip(MONEY_COUNTRIES[iso2], year=year, amount=Decimal(amount), direction=direction)


def test_every_country_has_prices_and_one_currency_for_every_year():
    history = load_money_history()

    assert set(history.price_index) == set(MONEY_COUNTRIES)
    for iso2, country in MONEY_COUNTRIES.items():
        first, last = history.years(iso2)
        assert set(history.price_index[iso2]) == set(range(first, last + 1))
        for year in range(first, last + 1):
            assert [era.covers(year) for era in country.eras].count(True) == 1, (iso2, year)
        assert country.current_era.units_per_current == 1
        assert all(bool(era.note) == bool(era.source_url) for era in country.eras)


def test_a_trip_follows_the_index_ratio_and_the_fixed_euro_rate():
    index = load_money_history().price_index["FI"]
    trip = _trip("FI", 1972, "100")

    assert trip.today_year == 2025
    assert trip.amount_now == Decimal(100) / Decimal("5.94573") * (index[2025] / index[1972])
    assert estimate_text(trip.amount_now, trip.country.current_era) == "€150"


@pytest.mark.parametrize("iso2", sorted(MONEY_COUNTRIES))
def test_going_back_and_forth_returns_the_same_money(iso2):
    first, _last = year_range(iso2)
    then = _trip(iso2, first, "250")
    back = _trip(iso2, first, str(then.amount_now), DIRECTION_NOW)

    assert abs(back.amount_then - Decimal(250)) < Decimal("0.000001")


@pytest.mark.parametrize(
    ("iso2", "last_old_year", "ratio"),
    [
        ("FI", 1962, 100),
        ("PL", 1994, 10000),
        ("AU", 1965, "0.5"),
        ("NZ", 1966, "0.5"),
        ("SG", 1966, 1),
        ("IT", 2001, "1936.27"),
        ("KR", 1961, 10),
        ("MX", 1992, 1000),
        ("TR", 2004, 1000000),
        ("ZA", 1960, "0.5"),
    ],
)
def test_a_new_currency_changes_the_unit_and_not_the_value(iso2, last_old_year, ratio):
    country = MONEY_COUNTRIES[iso2]
    old, new = country.era(last_old_year), country.era(last_old_year + 1)

    assert old.code != new.code
    assert old.units_per_current / new.units_per_current == Decimal(ratio)


@pytest.mark.parametrize("year", [1959, 2025, 2030])
def test_years_outside_the_record_are_refused(year):
    with pytest.raises(ValueError, match="outside"):
        _trip("FI", year, "100")


def test_burger_prices_use_the_money_of_their_year():
    poland = build_burger_view(_trip("PL", 1994, "310000"))
    assert poland is not None
    assert poland.then.price == 31000
    assert poland.then_count == 10

    # 2000 and 2001 were published in euros while people still paid in francs.
    assert build_burger_view(_trip("FR", 2001, "100")) is None
    assert build_burger_view(_trip("FI", 1990, "100")) is None
    finland = build_burger_view(_trip("FI", 2005, "10"))
    assert finland is not None and finland.then.euro_area_average


def test_a_journey_uses_the_exchange_rate_and_prices_of_both_years():
    history = load_money_history()
    trip = _trip("US", 1985, "100")
    journey = build_journey(trip, MONEY_COUNTRIES["JP"])

    assert journey is not None
    assert journey.exchanged_then == 100 * history.exchange_rates["JP"][1985]
    # The American record ends a year earlier, so both sides are compared in that year.
    assert journey.today_year == 2024
    index = history.price_index["JP"]
    assert journey.exchanged_then_today == journey.exchanged_then * index[2024] / index[1985]
    assert journey.reach == journey.exchanged_then_today / journey.exchanged_today


def test_a_journey_between_two_old_euro_currencies_matches_the_fixed_rates():
    journey = build_journey(_trip("FI", 2000, "594.573"), MONEY_COUNTRIES["FR"])

    assert journey is not None
    assert abs(journey.exchanged_then - Decimal("655.957")) < Decimal("1.5")


def test_records_that_would_mislead_are_left_out():
    history = load_money_history()

    # Until 1994 China ran an official and a market rate side by side.
    assert min(history.exchange_rates["CN"]) == 1994
    # The Indian price in the source is a chicken burger, not a Big Mac.
    assert "IN" not in history.burger_prices
    # An index year from before the koruna existed describes Czechoslovak money.
    assert min(history.price_index["CZ"]) == 1993


def test_a_journey_is_absent_without_reviewed_rates():
    assert build_journey(_trip("FI", 1970, "100"), MONEY_COUNTRIES["JP"]) is None
    assert build_journey(_trip("FI", 1990, "100"), MONEY_COUNTRIES["PL"]) is None
    assert journey_years("FI", "PL") is None
    assert journey_years("FI", "FI") is None
    assert journey_years("SG", "JP") == (1981, 2024)
    assert journey_years("FI", "JP") == (1971, 2024)


def test_year_change_finds_the_steepest_year():
    japan = year_change("JP", 1974)
    assert japan is not None and japan.steepest
    assert 23 < japan.percent < 24
    assert year_change("JP", 1973).steepest is False
    assert year_change("FI", 1960) is None


@pytest.mark.parametrize(
    ("value", "text"), [("149.96", "150"), ("1327", "1330"), ("9.876", "9.88"), ("0", "0")]
)
def test_estimates_never_look_exact(value, text):
    assert f"{rounded(Decimal(value)):f}" == text


def test_small_and_plain_amounts_read_naturally():
    zloty = MONEY_COUNTRIES["PL"].current_era
    assert estimate_text(Decimal("0.0004"), zloty) == "under 0.01 zł"
    assert ratio_text(Decimal("9.96")) == "10"
    assert ratio_text(Decimal("6.34")) == "6.3"
    assert shilling_text(Decimal("3.625")) == "3 pounds, 12 shillings, 6 pence"
    assert shilling_text(Decimal("0.05")) == "1 shilling"


def test_the_daily_trip_is_shared_by_everyone_and_moves_on_the_next_day():
    start = date(2026, 1, 1)
    days = [daily_trip(start + timedelta(days=offset)) for offset in range(400)]

    assert days[0] == daily_trip(start)
    for today, tomorrow in pairwise(days):
        assert today.country != tomorrow.country
    for trip in days:
        assert trip.answer in trip.options
        assert list(trip.options) == sorted(set(trip.options)), trip
        assert trip.country.iso2 != "PL" or trip.year >= 1991
        assert period_photo(trip.country.iso2, trip.year), trip
    # The right answer is not always in the same place.
    assert {trip.options.index(trip.answer) for trip in days} == {0, 1, 2}


@pytest.mark.parametrize("iso2", sorted(MONEY_COUNTRIES))
@pytest.mark.parametrize("amount", ["0.05", "100", "90000000"])
def test_the_price_line_stays_inside_its_frame(iso2, amount):
    first, last = year_range(iso2)
    for year in (first, last):
        for chart, size in zip(
            build_price_line(_trip(iso2, year, amount)), CHART_SIZES, strict=True
        ):
            points = [tuple(map(float, pair.split(","))) for pair in chart["line"].split()]
            assert len(points) == last - first + 2
            assert all(0 <= x <= size.width and 0 <= y <= size.height for x, y in points)
            assert 3 <= len(chart["ticks"]) <= 6
            assert all(band["width"] > 0 for band in chart["bands"])


def test_example_sums_fit_an_ordinary_pocket_even_where_prices_ran_away():
    poland = MONEY_COUNTRIES["PL"]
    assert sample_amount(poland, 1992) == 100_000
    assert sample_amount(poland, 1972) == 1000
    assert sample_amount(MONEY_COUNTRIES["GB"], 1960) == 10
    for iso2, country in MONEY_COUNTRIES.items():
        for year in range(year_range(iso2)[0], year_range(iso2)[1] + 1):
            amount = sample_amount(country, year)
            assert amount == amount.to_integral_value() and amount >= 1, (iso2, year)


def test_income_is_the_economy_per_person_in_the_money_of_the_year():
    history = load_money_history()
    trip = _trip("FI", 1972, "100")
    view = build_income_view(trip)

    assert view is not None
    income = history.income_usd["FI"][1972] * history.exchange_rates["FI"][1972]
    assert view.per_day_then == income / 365
    assert 34 < view.per_day_then < 38
    assert 2.6 < view.days_then < 3
    assert 1 < view.days_now < 1.2
    assert view.weight == view.days_then / view.days_now


def test_income_needs_an_exchange_rate_for_that_year():
    assert build_income_view(_trip("FI", 1970, "100")) is None
    assert build_income_view(_trip("PL", 1992, "100000")) is None
    assert build_income_view(_trip("SG", 1980, "10")) is None
    # The dollar needs no exchange rate, so the American record starts with its prices.
    assert build_income_view(_trip("US", 1960, "10")) is not None


@pytest.mark.parametrize("iso2", sorted(MONEY_COUNTRIES))
def test_income_never_jumps_when_the_money_changes(iso2):
    """A wrong currency or a missing zero would show as a sudden step."""

    history = load_money_history()
    country = MONEY_COUNTRIES[iso2]
    first, last = history.years(iso2)
    incomes = {
        year: income / country.era(year).units_per_current
        for year in range(first, last + 1)
        if (income := history.income_per_day(iso2, year)) is not None
    }
    for year, income in incomes.items():
        if year + 1 in incomes:
            assert Decimal("0.8") < incomes[year + 1] / income < Decimal("1.45"), year


@pytest.mark.parametrize(
    ("days", "text"),
    [
        ("0.03", "under a tenth of a day"),
        ("0.44", "about 44% of a day"),
        ("0.97", "about 1 day"),
        ("2.79", "about 2.8 days"),
        ("150", "about 4.9 months"),
        ("1100", "about 3 years"),
    ],
)
def test_income_time_uses_the_unit_a_person_would(days, text):
    assert income_time_text(Decimal(days)) == text


@pytest.mark.parametrize("iso2", sorted(MONEY_COUNTRIES))
def test_any_ordinary_trip_can_become_a_question(iso2):
    first, last = year_range(iso2)
    for year in range(first, last + 1):
        trip = _trip(iso2, year, str(sample_amount(MONEY_COUNTRIES[iso2], year)))
        question = friend_trip(trip)
        assert question is not None and question == friend_trip(trip)
        assert question.answer in question.options


def test_a_question_needs_three_different_answers():
    assert friend_trip(_trip("PL", 1992, "10")) is None
    assert friend_trip(_trip("JP", 1972, "900000000000")) is None
