"""A day, a whole month or a whole year from three lists."""

from datetime import date

import pytest

from apps.exchange.moments import Moment, MomentChoices, years_before

LAST = date(2026, 12, 25)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ({"year": "1986", "month": "3", "day": "14"}, Moment(1986, 3, 14)),
        ({"year": "1986", "month": "3", "day": "0"}, Moment(1986, 3)),
        ({"year": "1986"}, Moment(1986)),
        # A day without a month says nothing.
        ({"year": "1986", "month": "0", "day": "14"}, Moment(1986)),
        # Three lists offer days that a month does not have.
        ({"year": "1986", "month": "6", "day": "31"}, Moment(1986, 6, 30)),
        ({"year": "2023", "month": "2", "day": "30"}, Moment(2023, 2, 28)),
        # What has not come yet becomes the newest of its kind.
        ({"year": "2026", "month": "12", "day": "31"}, Moment(2026, 12, 25)),
        ({"year": "2090", "month": "1"}, Moment(2026, 12)),
        ({"year": "2090"}, Moment(2026)),
        ({"year": "19x6"}, None),
        ({"year": "86"}, None),
        ({}, None),
    ],
)
def test_three_lists_become_a_time(given, expected):
    assert Moment.read(given, last=LAST) == expected


def test_a_time_knows_its_first_and_last_day():
    assert (Moment(2024, 2).first, Moment(2024, 2).last) == (date(2024, 2, 1), date(2024, 2, 29))
    assert (Moment(1986).first, Moment(1986).last) == (date(1986, 1, 1), date(1986, 12, 31))
    assert [Moment(1986, 3, 4).iso, Moment(1986, 3).iso, Moment(1986).iso] == [
        "1986-03-04",
        "1986-03",
        "1986",
    ]
    assert Moment(1986, 3).query == "year=1986&month=3"


def test_the_lists_offer_every_year_and_keep_an_older_one():
    choices = MomentChoices(Moment(1931), LAST)

    assert (choices.years[0], choices.years[-2], choices.years[-1]) == (2026, 1950, 1931)
    assert len(choices.months) == 12
    assert choices.jumps[-1] == (50, Moment(1976, 12, 25))


def test_the_same_day_years_ago_exists_in_every_year():
    assert years_before(date(2024, 2, 29), 1) == date(2023, 2, 28)
    assert years_before(date(2026, 3, 31), 10) == date(2016, 3, 31)
