"""The historical converter: the rate of a day, a month or a year, its line, its table, its file."""

import csv
import io
import json
import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from apps.countries.models import Currency
from apps.exchange.cache import HistoricalSeriesGateway
from apps.exchange.domain import (
    ObservationGranularity,
    ProviderPolicyMode,
    RateQuote,
    RateSeriesGrouping,
)
from apps.exchange.moments import Moment
from apps.exchange.providers.base import FxProviderUnavailable
from apps.exchange.providers.frankfurter import parse_series_payload
from apps.exchange.rate_past import RatePoint, answer_at, rows_of
from apps.exchange.tests.test_last_rates import _countries  # noqa: F401
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401
from apps.exchange.web.old_money import first_day
from apps.exchange.web.remembered import LAST_PAIR_COOKIE

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_countries", "_assets")]

PLACES = {
    "amount": "100",
    "source_currency": "EUR",
    "source_country": "FI",
    "destination_currency": "JPY",
    "destination_country": "JP",
}


class Service:
    """Rates that can be counted by head: 30 on the first of a month, and 0.1 more every day."""

    def __init__(self) -> None:
        self.on = True
        self.asked: list[tuple[str, str, date, date]] = []
        self.days = (date(1971, 1, 4), date(2999, 1, 1))

    def rate(self, day: date) -> Decimal:
        return Decimal(30) + Decimal(day.day - 1) / 10

    def rate_series(self, base, quote, start_date, end_date, grouping, policy):
        self.asked.append((base, quote, start_date, end_date))
        if not self.on:
            raise FxProviderUnavailable("Silent.")
        monthly = policy.mode is ProviderPolicyMode.PINNED
        day, rows = start_date, []
        while day <= end_date:
            last_of_month = (day + timedelta(days=1)).day == 1
            first = day == start_date or day.day == 1
            wanted = (
                last_of_month
                if monthly
                else self.days[0] <= day <= self.days[1]
                and (grouping is RateSeriesGrouping.DAILY or first)
            )
            if wanted:
                shown = day if grouping is RateSeriesGrouping.DAILY else day.replace(day=1)
                rows.append(
                    {
                        "date": shown.isoformat(),
                        "base": base,
                        "quote": quote,
                        "rate": self.rate(day),
                    }
                )
            day += timedelta(days=1)
        return parse_series_payload(
            rows,
            expected_base=base,
            expected_quote=quote,
            start_date=start_date,
            end_date=end_date,
            grouping=grouping,
            policy=policy,
            fetched_at=datetime.now(UTC),
        )

    def quotes_on(self, base, quotes, day, policy):
        self.asked.append((base, "*", day, day))
        if not self.on:
            raise FxProviderUnavailable("Silent.")
        return {
            code: RateQuote(
                base_currency=base,
                quote_currency=code,
                rate=Decimal(4),
                requested_date=day,
                effective_date=day,
                fetched_at=datetime.now(UTC),
                provider_policy=policy,
                provider_keys=("TEST",),
                historical=True,
                observation_granularity=ObservationGranularity.DAILY,
            )
            for code in quotes
            if code in {"USD", "SEK", "DEM"}
        }


@pytest.fixture(autouse=True)
def service():
    cache.clear()
    one = Service()
    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            side_effect=lambda: HistoricalSeriesGateway(one),
        ),
        patch("apps.exchange.views.build_rate_provider", return_value=one),
        # The answer never needs the conversion of one day.
        patch("apps.exchange.views.build_historical_quote_gateway", side_effect=AssertionError),
    ):
        yield one
    cache.clear()


def _words(page: str) -> str:
    bare = re.sub(r"<script.*?</script>", "", page, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", bare))


def _ask(client, **changes):
    response = client.get(reverse("historical_rate"), PLACES | {"year": "1986"} | changes)
    assert response.status_code == 200
    page = response.content.decode()
    return response, _words(page), page


def _json(page: str, name: str):
    found = re.search(rf'id="{name}"[^>]*>(.*?)</script>', page, re.S)
    return json.loads(found[1]) if found else None


def test_a_day_has_its_rate_both_ways_in_the_money_of_that_day(client):
    response, words, page = _ask(client, month="3", day="14")

    assert "1 FIM = 31.3 JPY" in words
    assert "10 JPY = 0.31949 FIM" in words
    assert "Rate of 14 March 1986" in words
    assert "3130" in words
    assert "The money then was the Finnish markka, so this is 100 FIM, not 100 EUR." in words
    assert "What if you mean 100 EUR?" in words
    assert "What it bought: In 1986 ¥3130 bought about as much in Japan as ¥" in words
    assert _json(page, "past-scene")["codes"] == {"source": "FIM", "destination": "JPY"}
    assert _json(page, "past-scene")["names"] == {"source": "Finnish markka"}
    assert response["Cache-Control"] == "private, no-store"


def test_a_weekend_takes_the_last_rate_before_it(client, service):
    service.rate = lambda day: Decimal(40) if day == date(1986, 3, 14) else Decimal(30)
    original = service.rate_series

    def weekdays(*asked):
        series = original(*asked)
        points = tuple(one for one in series.points if one.observation_date.weekday() < 5)
        return replace(series, points=points)

    service.rate_series = weekdays
    _response, words, _page = _ask(client, month="3", day="16")

    assert "1 FIM = 40 JPY" in words
    assert "Banks set no rate on Sunday, 16 March, so this is the last one before it." in words


def test_a_month_and_a_year_are_averages_of_working_days(client):
    _response, words, page = _ask(client, month="3")
    # The first was a Saturday, and the table counts the same days as the average.
    assert page.split("<tbody>")[1].split("</tbody>")[0].count("<tr") == 21
    # March 1986 had 21 working days, from the 3rd to the 31st.
    days = [day for day in range(1, 32) if date(1986, 3, day).weekday() < 5]
    middle = Decimal(30) + sum(Decimal(day - 1) / 10 for day in days) / len(days)

    assert f"1 FIM = {middle:.3f}".rstrip("0") in words
    assert "Average for March 1986, from 21 working days" in words
    assert "Average for 1986, from 261 working days" in _ask(client)[1]


def test_the_table_has_the_days_of_the_month_and_marks_the_chosen_one(client):
    _response, words, page = _ask(client, month="3", day="14")

    assert "FIM to JPY, March 1986" in words
    rows = re.findall(r"<tr(.*?)</tr>", page.split("<tbody>")[1], re.S)
    assert len(rows) == 21
    assert [index for index, row in enumerate(rows) if "aria-current" in row] == [9]
    assert "Fri, 14 March 31.30 0.3195 3130" in words
    assert "Highest 33.00 31 March 1986" in words
    assert "Lowest 30.20 3 March 1986" in words
    # A row leads to its own day.
    assert "year=1986&amp;month=3&amp;day=3" in page or "year=1986&month=3&day=3" in page


@pytest.mark.parametrize(
    ("asked", "title", "rows"),
    [
        ({}, "FIM to JPY, 1986", 12),
        ({"month": "3", "span": "year"}, "FIM to JPY, 1986", 12),
        ({"span": "decade"}, "FIM to JPY, 1981–1990", 10),
        ({"span": "all"}, "FIM to JPY, 1960–2025", 66),
        (
            {"span": "own", "from": "1986-01-01", "to": "1986-06-30", "step": "month"},
            "January 1986 – June 1986",
            6,
        ),
        (
            {"span": "own", "from": "1986-06-30", "to": "1980-01-01", "step": "year"},
            "January 1980 – June 1986",
            7,
        ),
    ],
)
def test_periods_of_the_table(client, asked, title, rows):
    _response, words, page = _ask(client, **asked)

    assert title in words
    assert page.split("<tbody>")[1].split("</tbody>")[0].count("<tr") == rows
    assert len(_json(page, "history-points")) >= rows


def test_all_years_name_the_money_of_each_year(client):
    _response, words, _page = _ask(client, span="all")

    assert "1 EUR = " in words
    assert "1986 1 FIM = 33.242 JPY" in words
    assert "The line counts old money in the money that replaced it" in words
    assert "Yearly averages of the World Bank." in words


def test_own_dates_take_the_chosen_time_along(client):
    asked = {"span": "own", "from": "2010-01-01", "to": "2012-12-31", "step": "month"}
    _response, words, page = _ask(client, month="3", **asked)

    assert _json(page, "past-scene")["moment"] == {"year": 2012, "month": 12, "day": 31}
    assert "EUR to JPY, January 2010 – December 2012" in words


def test_a_very_long_table_of_days_becomes_months(client):
    asked = {"span": "own", "from": "2010-01-01", "to": "2020-12-31", "step": "day"}
    _response, _text, page = _ask(client, year="2015", **asked)

    assert page.split("<tbody>")[1].split("</tbody>")[0].count("<tr") == 132


def test_before_the_daily_rates_a_month_has_one_rate(client):
    _response, words, _page = _ask(
        client,
        year="1965",
        month="5",
        source_currency="USD",
        source_country="US",
    )

    assert "Average for May 1965" in words
    assert "working days" not in words
    assert "1 USD = 33 JPY" in words


def test_so_far_back_only_the_year_is_known(client, service):
    service.days = (date(2999, 1, 1), date(2999, 1, 1))
    _response, words, _page = _ask(
        client, year="1962", month="5", destination_country="SE", destination_currency="SEK"
    )

    assert "Average for 1962" in words
    assert "We have no rates of single days so far back, so this is the year." in words


def test_a_silent_service_leaves_the_average_of_the_year(client, service):
    service.on = False
    _response, words, _page = _ask(client, month="3")

    assert "Average for 1986" in words
    assert "The rates of single days could not be loaded, so this is the year." in words


def test_a_silent_service_without_yearly_rates_says_so(client, service):
    service.on = False
    _response, words, page = _ask(
        client,
        source_currency="HUF",
        source_country="",
        destination_currency="KWD",
        destination_country="",
    )

    assert "We could not load this rate. Please try again in a minute." in words
    assert re.search(r'id="rate-history"[^>]*hidden', page)


def test_the_same_money_on_both_sides(client):
    _response, words, _page = _ask(
        client, year="2010", destination_currency="EUR", destination_country="FR"
    )

    assert "Both sides used the same money then." in words


def test_a_sum_that_cannot_be_read_leaves_the_rate(client):
    _response, words, _page = _ask(client, month="3", day="14", amount="ten")

    assert "1 FIM = 31.3 JPY" in words
    assert "Enter an amount such as" in words
    assert "Choose two currencies." in _ask(client, source_currency="XXX")[1]


def test_the_next_visit_opens_with_this_pair(client):
    response, *_ = _ask(client, destination_currency="IDR", destination_country="ID")

    assert response.cookies[LAST_PAIR_COOKIE].value == "EUR-FI-IDR-ID"


def test_a_street_of_that_year_and_only_for_a_chosen_country(client):
    assert _json(_ask(client, year="1971")[2], "past-scene")["photos"]["destination"]["landmark"]
    assert "source" not in _json(_ask(client, source_country="")[2], "past-scene")["photos"]


def test_a_plate_has_the_mark_of_the_money_of_its_year(client):
    def marks(**asked: str) -> str:
        return _ask(client, destination_mark="JPY", **asked)[2]

    # The form says euro, and Finland paid in markka.
    assert 'name="source_mark" value="FIM"' in marks(year="1972", source_mark="EUR")
    assert "plate-mark" not in marks(year="1975", source_mark="FIM")
    assert 'name="source_mark" value="EUR"' in marks(year="2010", source_mark="FIM")


def test_the_first_day_counts_the_money_before_the_euro():
    yen = ("JP", "JPY")
    assert Currency.objects.filter(code="FIM").exists()

    assert [money.code for money in first_day(("FI", "EUR"), yen)[1:]] == ["FIM", "JPY"]
    assert [money.code for money in first_day(("", "EUR"), yen)[1:]] == ["EUR", "JPY"]


# ---------- The file and the table of all currencies ----------


def test_the_file_has_the_rows_of_the_screen(client):
    response = client.get(
        reverse("historical_rates_file"), PLACES | {"year": "1986", "month": "3", "day": "14"}
    )
    rows = list(csv.reader(io.StringIO(response.content.decode())))

    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert 'filename="fim-jpy-month-1986-03-14.csv"' in response["Content-Disposition"]
    assert rows[0] == ["date", "FIM/JPY", "JPY/FIM"]
    assert rows[1] == ["1986-03-03", "30.20", "0.0331126"]
    assert len(rows) == 22
    assert client.get(reverse("historical_rates_file"), {"year": "1986"}).status_code == 404


def test_all_currencies_on_one_day_are_asked_for_once(client, service):
    asked = PLACES | {"year": "1986", "month": "3", "day": "14"}
    page = _words(client.get(reverse("historical_rates_table"), asked).content.decode())
    client.get(reverse("historical_rates_table"), asked)

    assert "US dollar 1 FIM = 4 USD 1 USD = 0.25 FIM" in page
    assert "Deutsche Mark" in page or "German mark" in page
    # Nobody paid in euros then.
    assert "Euro" not in page
    assert service.asked == [("FIM", "*", date(1986, 3, 14), date(1986, 3, 14))]


def test_all_currencies_without_the_service(client, service):
    service.on = False
    page = client.get(reverse("historical_rates_table"), PLACES | {"year": "1986"})

    assert "We could not load this rate." in page.content.decode()


# ---------- The page ----------


def test_the_page_says_what_it_is_and_opens_at_once(client, service):
    response = client.get(reverse("historical_rates"))
    page = response.content.decode()

    assert response.status_code == 200
    assert re.search(r"<h1[^>]*>\s*Historical currency converter\s*</h1>", page)
    assert "Historical rate" in page
    assert "In the past" not in page
    # No source is asked before the page is there; the script asks then.
    assert service.asked == []
    assert "data-waiting" in page
    year = timezone.localdate().year - 1
    assert re.search(rf'<option value="{year}"\s+selected>', page)


def test_an_address_with_a_date_brings_its_answer_along(client):
    response = client.get(
        reverse("historical_rates"), PLACES | {"year": "1986", "month": "3", "day": "14"}
    )
    page = response.content.decode()

    assert "1 FIM = 31.3 JPY" in _words(page)
    assert "FIM to JPY, March 1986" in _words(page)
    assert "data-waiting" not in page
    assert 'data-past-styles="' in page


def test_two_countries_are_enough_for_an_address(client):
    asked = {"source_country": "FI", "destination_country": "JP", "year": "1986", "amount": "100"}
    page = client.get(reverse("historical_rates"), asked).content.decode()

    assert "FIM to JPY, 1986" in _words(page)


def test_without_scripts_the_form_answers_a_whole_year(client):
    chosen = PLACES | {"rate_mode": "historical", "year": "1986", "month": "0", "day": "0"}
    page = _words(client.post(reverse("converter"), chosen).content.decode())

    assert "Average for 1986, from 261 working days" in page


@pytest.mark.parametrize("action", [{"action": "swap"}, {}])
def test_the_panel_keeps_the_chosen_time(client, action):
    chosen = PLACES | {"rate_mode": "historical", "year": "1986", "month": "0", "day": "0"}
    response = client.post(
        reverse("converter"), chosen | action | {"conversion_active": "1"}, HTTP_HX_REQUEST="1"
    )
    page = response.content.decode()

    assert response.status_code == 200
    assert re.search(r'<option value="1986"\s+selected>', page)
    assert 'data-has-result="false"' in page


def test_the_page_can_be_found_in_both_languages(client):
    sitemap = client.get(reverse("sitemap")).content.decode()

    assert "/historical-rates/" in sitemap
    page = client.get("/uk/historical-rates/").content.decode()
    assert "Історичний конвертер валют" in page
    assert "Історичний курс" in page


# ---------- Counting ----------


def test_a_rate_too_old_for_the_day_is_no_answer():
    points = [RatePoint(date(1986, 3, 3), Decimal(30))]

    assert answer_at(Moment(1986, 3, 10), points).rate == 30
    assert answer_at(Moment(1986, 3, 11), points) is None
    assert answer_at(Moment(1986, 3, 2), points) is None
    assert answer_at(Moment(1987), points) is None


def test_rows_of_months_have_the_lowest_and_the_highest():
    points = [
        RatePoint(date(1986, 3, 3), Decimal(30)),
        RatePoint(date(1986, 3, 4), Decimal(34)),
        RatePoint(date(1986, 4, 1), Decimal(40)),
    ]
    march, april = rows_of(points, "month")

    assert (march.rate, march.low, march.high, march.count) == (32, 30, 34, 2)
    assert (april.moment.iso, april.rate) == ("1986-04", 40)
