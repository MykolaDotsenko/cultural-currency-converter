from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from html import unescape
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.culture.holiday_regions import CITY_HOLIDAY_REGIONS
from apps.culture.models import CulturalProfile, PublicHolidayObservation, TypicalPrice
from apps.culture.services import select_typical_prices
from apps.exchange.city_prices import current_city_prices, priced_cities, prices_by_city
from apps.exchange.providers.base import FxProviderUnavailable
from apps.travel import trip_check_presentation
from apps.travel.models import (
    SavedScenario,
    SavedScenarioKind,
    SavedScenarioObservation,
    SavedScenarioObservationKind,
    SavedScenarioSpendEntry,
)

TODAY = date(2027, 3, 16)  # a Tuesday
NOW = datetime(2027, 3, 16, 10, tzinfo=UTC)
SAVED = datetime(2027, 1, 10, 10, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _page(settings, monkeypatch):
    settings.VITE_DEV_SERVER_ENABLED = True
    monkeypatch.setattr("django.utils.timezone.now", lambda: NOW)


@pytest.fixture
def places(db):
    eur = Currency.objects.create(code="EUR", name="Euro")
    jpy = Currency.objects.create(code="JPY", name="Japanese yen", minor_units=0)
    japan = Country.objects.create(iso2="JP", iso3="JPN", name="Japan")
    finland = Country.objects.create(iso2="FI", iso3="FIN", name="Finland")
    CountryCurrency.objects.create(country=japan, currency=jpy, is_primary=True, source="t")
    CountryCurrency.objects.create(country=finland, currency=eur, is_primary=True, source="t")
    return {
        "eur": eur,
        "jpy": jpy,
        "japan": japan,
        "finland": finland,
        "tokyo": City.objects.create(country=japan, slug="tokyo", name="Tokyo"),
    }


@pytest.fixture
def owner(db, client):
    user = get_user_model().objects.create_user("check-owner", password="Owner-Password-865!")
    client.force_login(user)
    return user


@pytest.fixture
def trip(places, owner):
    return _trip(places, owner)


def _trip(places, owner, **changes):
    fields = {
        "kind": SavedScenarioKind.TRIP,
        "title": "Cherry blossoms",
        "source_currency": places["eur"],
        "destination_currency": places["jpy"],
        "destination_country": places["japan"],
        "destination_city": places["tokyo"],
        "source_amount": Decimal("1400"),
        "travelers": 2,
        "travel_start_date": date(2027, 3, 28),
        "travel_end_date": date(2027, 4, 6),
    } | changes
    scenario = SavedScenario.objects.create(user=owner, **fields)
    SavedScenario.objects.filter(pk=scenario.pk).update(created_at=SAVED)
    _rate(scenario, "182", date(2027, 1, 9), kind=SavedScenarioObservationKind.INITIAL, at=SAVED)
    return scenario


def _rate(scenario, rate, day, *, kind=SavedScenarioObservationKind.RECHECK, at=NOW, stale=False):
    row = SavedScenarioObservation.objects.create(
        scenario=scenario,
        kind=kind,
        input_amount=scenario.source_amount,
        output_amount=scenario.source_amount * Decimal(rate),
        rate=Decimal(rate),
        effective_date=day,
        fetched_at=at,
        provider_keys=["ecb"],
        stale=stale,
    )
    SavedScenarioObservation.objects.filter(pk=row.pk).update(recorded_at=at)
    return row


def _price(places, low, high, *, seen, checked, label="Casual meal", category="casual_meal"):
    return TypicalPrice.objects.create(
        country=places["japan"],
        city_ref=places["tokyo"],
        category=category,
        unit={"casual_meal": "meal", "coffee": "serving"}[category],
        label=label,
        amount_low=Decimal(low),
        amount_high=Decimal(high),
        currency=places["jpy"],
        source_name="Price source",
        source_url="https://example.com/prices",
        observed_at=seen,
        verified_at=checked,
        is_published=True,
    )


def _holiday(places, day, name):
    return PublicHolidayObservation.objects.create(
        country=places["japan"],
        date=day,
        name=name,
        national_holiday=True,
        source_name="Holiday source",
        source_url="https://example.com/holidays",
        source_retrieved_at=NOW,
        is_published=True,
    )


def _open(client, scenario):
    response = client.get(reverse("trip_check", args=(scenario.pk,)))
    assert response.status_code == 200
    text = unescape(response.content.decode()).replace("\u00a0", " ")
    text = " ".join(text.replace("<strong>", "").replace("</strong>", "").split())
    return response.context["check"], text


def test_changes_lead_with_the_figures_of_then_and_now(client, places, trip):
    _price(places, "800", "2000", seen=date(2027, 1, 2), checked=SAVED - timedelta(days=5))
    _price(places, "900", "2200", seen=date(2027, 3, 1), checked=NOW - timedelta(days=10))
    _rate(trip, "174.5", date(2027, 3, 15))

    check, text = _open(client, trip)

    assert check["headline"] == "Two things changed"
    assert [change["kind"] for change in check["changes"]] == ["rate", "price"]
    assert "244 300 JPY" in text
    assert "10 500 JPY less than when you saved it (\u22124.1%)" in text
    assert "900\u20132200 JPY" in text
    assert "It was 800\u20132000 JPY when you saved the trip." in text
    assert text.index("Two things changed") < text.index("Your money there")


def test_nothing_changed_is_a_complete_answer(client, places, trip):
    _price(places, "800", "2000", seen=date(2027, 1, 2), checked=SAVED - timedelta(days=5))
    _price(places, "800", "2000", seen=date(2027, 3, 1), checked=NOW - timedelta(days=10))
    _rate(trip, "182.9", date(2027, 3, 15))

    check, text = _open(client, trip)

    assert check["headline"] == "Nothing has changed"
    assert check["changes"] == []
    assert "No real change: the exchange rate (0.5% higher) and 1 local price." in text
    assert "Since you saved it" in text  # the section keeps its name for screen readers


def test_a_price_without_an_earlier_one_is_not_called_unchanged(client, places, trip):
    _price(places, "800", "2000", seen=date(2027, 3, 1), checked=NOW - timedelta(days=10))
    _rate(trip, "182", date(2027, 3, 15))

    check, text = _open(client, trip)

    assert check["headline"] == "No changes we know of"
    assert "Checked after you saved the trip: 1 local price, listed below." in text


@pytest.mark.parametrize(
    ("day", "stale", "needed"),
    [
        (date(2027, 3, 13), False, False),
        (date(2027, 3, 12), False, True),
        (date(2027, 3, 16), True, True),
    ],
)
def test_an_old_rate_is_the_one_thing_to_check(client, trip, day, stale, needed):
    _rate(trip, "182", day, stale=stale)

    check, _text = _open(client, trip)

    assert check["rate_check"]["needed"] is needed
    assert (check["headline"] == "One thing to check: the rate") is needed
    # An old rate says nothing about today, so it is not listed among the things that stayed.
    assert ("the exchange rate" in check["same_text"]) is not needed


def test_the_money_of_a_day_is_for_one_person(client, places, trip):
    check, text = _open(client, trip)

    assert check["day"]["sum"].replace("\u00a0", " ") == "12 700 JPY"
    assert "a day for each person: 254 800 JPY for 10 days and 2 people." in text


def test_the_money_of_a_day_is_judged_only_when_every_price_is_there(client, places, trip):
    check, text = _open(client, trip)
    assert check["enough"] is None

    for category, low, high in (("transit", 180, 330), ("groceries", 1280, 2250)):
        TypicalPrice.objects.create(
            country=places["japan"],
            city_ref=places["tokyo"],
            category=category,
            label=category,
            amount_low=low,
            amount_high=high,
            currency=places["jpy"],
            source_name="Price source",
            source_url="https://example.com/prices",
            observed_at=TODAY,
            verified_at=NOW,
            is_published=True,
        )
    for category, low, high in (("coffee", 260, 900), ("casual_meal", 900, 2200)):
        TypicalPrice.objects.filter(category=category).delete()
        _price(places, low, high, seen=TODAY, checked=NOW, category=category)

    check, text = _open(client, trip)
    # 12 740 yen a day against a day of 3700 to 8210 yen.
    assert check["enough"]["level"] == "comfortable"
    assert "Comfortable for everyday things in Tokyo." in text
    assert "Your hotel, flights and shopping are not counted." in text
    assert "amount=254800&currency=JPY&there=JP%3Atokyo&days=10&people=2" in check["enough"]["url"]


def test_a_plain_trip_already_under_way_still_shares_the_whole_sum(client, places, owner):
    trip = _trip(
        places,
        owner,
        travel_start_date=TODAY - timedelta(days=4),
        travel_end_date=TODAY + timedelta(days=5),
    )

    check, _text = _open(client, trip)

    assert check["timing"] == "Your trip is on"
    assert check["day"]["days"] == 10


def test_a_budget_keeps_its_saved_rate_and_counts_what_is_left(client, places, owner):
    budget = _trip(places, owner, kind=SavedScenarioKind.BUDGET)
    _rate(budget, "174.5", date(2027, 3, 15))
    SavedScenarioSpendEntry.objects.create(
        scenario=budget, amount=Decimal("54800"), submission_key=uuid4()
    )

    check, text = _open(client, budget)

    assert "Your budget keeps the rate you saved." in text
    assert "200 000 JPY left for 10 days and 2 people." in text
    assert check["offline_revision"]
    assert "data-offline-trip-control" in text


def test_without_dates_the_page_asks_for_them(client, places, owner):
    trip = _trip(places, owner, travel_start_date=None, travel_end_date=None)

    check, text = _open(client, trip)

    assert check["needs_dates"]
    assert check["holidays"] is None
    assert reverse("edit_saved_scenario", args=(trip.pk,)) in text


def test_holidays_of_the_stay_are_named_and_others_are_not(client, places, trip):
    _holiday(places, date(2027, 3, 27), "The day before")
    _holiday(places, date(2027, 4, 6), "The last day")
    _holiday(places, date(2027, 4, 7), "The day after")

    check, text = _open(client, trip)

    assert [row["label"] for row in check["holidays"]["facts"]["rows"]] == ["The last day"]
    assert "Tuesday, 6 Apr" in text
    assert "may be closed" in text
    assert "fall on a holiday" not in text


def test_no_holiday_and_no_list_of_holidays_are_different_answers(client, places, trip):
    _check, without_list = _open(client, trip)
    _holiday(places, date(2027, 1, 1), "New Year")
    _check, with_list = _open(client, trip)

    assert "We have no holiday list for Japan for these dates yet." in without_list
    assert "No public holidays in Tokyo from 28 Mar 2027 to 6 Apr 2027." in with_list


def test_two_payment_tips_are_shown_with_their_source(client, places, trip):
    CulturalProfile.objects.create(
        country=places["japan"],
        cash_usage="Carry some cash.",
        tipping="Tips are not expected.",
        atm_notes="Look for a sign.",
        source_name="Tourist board",
        source_url="https://example.com/pay",
        verified_at=NOW,
        is_published=True,
    )

    check, text = _open(client, trip)

    assert [tip["label"] for tip in check["payment"]["tips"]] == ["Cash", "Tipping"]
    assert "Tourist board" in text


@pytest.mark.parametrize(
    ("broken", "name", "still_there"),
    [
        ("review_rate", "the exchange rate", "Holidays while you are there"),
        ("review_prices", "local prices", "About 12 700 JPY"),
        ("build_trip_holidays", "holidays", "About 12 700 JPY"),
        ("_payment", "payment advice", "About 12 700 JPY"),
        ("day_money", "money for a day", "Holidays while you are there"),
    ],
)
def test_a_part_that_fails_is_named_and_hides_nothing_else(
    client, trip, monkeypatch, broken, name, still_there
):
    def fail(*_args, **_kwargs):
        raise DatabaseError("synthetic")

    monkeypatch.setattr(trip_check_presentation, broken, fail)

    check, text = _open(client, trip)

    assert check["missing_text"] == name
    assert check["headline"] == "We could not check everything"
    assert still_there in text


def test_opening_the_page_writes_nothing_and_asks_nobody_for_a_rate(client, trip, monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("The page asked for a rate.")

    monkeypatch.setattr("apps.travel.scenario_web.build_latest_quote_gateway", fail)
    monkeypatch.setattr("apps.travel.scenario_web.quote_conversion", fail)

    with CaptureQueriesContext(
        connection,
    ) as queries:
        _open(client, trip)

    assert all(query["sql"].lstrip("( ").startswith("SELECT") for query in queries)


def test_checking_the_rate_comes_back_to_this_page(client, trip, monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise FxProviderUnavailable("synthetic")

    monkeypatch.setattr("apps.travel.scenario_web.quote_conversion", unavailable)
    url = reverse("recheck_saved_scenario", args=(trip.pk,))

    here = client.post(url, {"return_to": "trip_check"})
    elsewhere = client.post(url, {"return_to": "https://example.com/"})

    assert here.url == reverse("trip_check", args=(trip.pk,))
    assert elsewhere.url == reverse("saved_scenario_detail", args=(trip.pk,))
    assert trip.observations.count() == 1


def test_one_currency_needs_no_rate(client, places, owner):
    trip = _trip(
        places,
        owner,
        destination_currency=places["eur"],
        destination_country=places["finland"],
        destination_city=None,
    )

    check, text = _open(client, trip)

    assert check["rate_check"] is None
    assert "so there is no rate to check" in text


def test_a_finished_trip_leaves_nothing_to_do(client, places, owner):
    trip = _trip(
        places, owner, travel_start_date=date(2027, 2, 1), travel_end_date=date(2027, 2, 9)
    )

    check, text = _open(client, trip)
    detail = client.get(reverse("saved_scenario_detail", args=(trip.pk,))).content.decode()

    assert check["headline"] == "This trip has ended"
    assert "Check the rate now" not in text
    assert reverse("trip_check", args=(trip.pk,)) not in detail


def test_only_the_owner_opens_it_and_a_purchase_has_no_such_page(client, places, trip, owner):
    url = reverse("trip_check", args=(trip.pk,))
    response = client.get(url)
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert "no-store" in response["Cache-Control"]
    assert url in client.get(reverse("saved_scenario_detail", args=(trip.pk,))).content.decode()

    SavedScenario.objects.filter(pk=trip.pk).update(kind=SavedScenarioKind.SHOPPING)
    assert client.get(url).status_code == 404
    SavedScenario.objects.filter(pk=trip.pk).update(kind=SavedScenarioKind.TRIP)

    client.force_login(get_user_model().objects.create_user("other", password="Other-Pass-865!"))
    assert client.get(url).status_code == 404
    client.logout()
    assert client.get(url).status_code == 302


def test_a_newer_price_replaces_the_older_one_everywhere(places):
    _price(places, "800", "2000", seen=date(2027, 1, 2), checked=SAVED)
    _price(places, "900", "2200", seen=date(2027, 3, 1), checked=NOW)

    chosen = select_typical_prices(
        country=places["japan"],
        city=places["tokyo"],
        currency_code="JPY",
        converted_amount=Decimal(0),
        as_of=TODAY,
        limit=3,
    )
    cities = priced_cities(as_of=TODAY)
    city = cities["JP:tokyo"]

    assert [price.amount_low for price in chosen] == [Decimal("900")]
    assert current_city_prices(city, as_of=TODAY)["casual_meal"].amount_low == Decimal("900")
    many = prices_by_city([city], as_of=TODAY)
    assert many["JP:tokyo"]["casual_meal"].amount_low == Decimal("900")


def test_the_home_card_leads_here_and_rounds_its_figures(client, places, owner):
    budget = _trip(places, owner, kind=SavedScenarioKind.BUDGET, travel_end_date=date(2027, 4, 13))
    _rate(budget, "174.5", date(2027, 3, 15))

    html = client.get(reverse("converter")).content.decode().replace("\u00a0", " ")
    text = " ".join(html.split())

    assert f'href="{reverse("trip_check", args=(budget.pk,))}">Before you go</a>' in text
    assert "About 14 988 JPY per day" in text
    assert "10 500 JPY less" in text


def test_holidays_of_the_region_count_for_a_trip_to_its_city(client, places, trip):
    tokyo = trip.destination_city
    row = _holiday(places, date(2027, 4, 5), "Regional day")
    PublicHolidayObservation.objects.filter(pk=row.pk).update(
        national_holiday=False, subdivision_codes=["JP-13"]
    )

    with patch.dict(CITY_HOLIDAY_REGIONS, {("JP", tokyo.slug): "JP-13"}):
        check, text = _open(client, trip)
    assert [row["label"] for row in check["holidays"]["facts"]["rows"]] == ["Regional day"]
    assert "Monday, 5 Apr 2027" in text

    check, _text = _open(client, trip)
    assert check["holidays"]["facts"] is None


def test_a_long_holiday_that_fills_the_trip_is_said_first(client, places, trip):
    for day in (30, 31):
        _holiday(places, date(2027, 3, day), "Long holiday")
    for day in range(1, 9):
        _holiday(places, date(2027, 4, day), "Long holiday")

    check, text = _open(client, trip)

    (row,) = check["holidays"]["facts"]["rows"]
    # The whole period is shown, the count stops at the last day of the stay.
    assert row["value"] == "30 Mar \u2013 8 Apr 2027"
    assert "8 of the 10 days fall on a holiday." in text
