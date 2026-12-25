from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.countries.models import Country
from apps.countries.travel_notice import TRAVEL_NOTICES, may_be_suggested, travel_notice_for
from apps.culture.explore_collections import ExploreCollectionKind, build_explore_collections
from apps.culture.public_holidays import missing_holiday_years
from apps.culture.time_machine import daily_trip
from apps.exchange.look_next import PlaceOption, suggest_places
from apps.exchange.tests.test_usual_day import Gateway
from apps.travel.models import SavedScenario
from apps.travel.trip_holidays import build_trip_holidays

WARNING = "Ukraine is at war."


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def places(db):
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())


def test_every_notice_names_a_dated_official_source():
    for code, notice in TRAVEL_NOTICES.items():
        assert notice.country_code == code
        assert notice.source_url.startswith("https://")
        assert notice.source_updated_on <= notice.read_on
    assert travel_notice_for("ua") is TRAVEL_NOTICES["UA"]
    assert travel_notice_for("PL") is None


def test_guides_warn_before_prices_and_do_not_list_days_off(client, places):
    for address in (
        reverse("country_money_profile", args=("UA",)),
        reverse("city_money_profile", args=("UA", "kyiv")),
    ):
        page = client.get(address).content.decode()
        assert page.index(WARNING) < page.index("Your guide at a glance")
        assert "https://www.gov.uk/foreign-travel-advice/ukraine" in page
        assert "Public holidays are working days now" in page
        assert "\u20b4" in page or "UAH" in page
    other = client.get(reverse("country_money_profile", args=("PL",))).content.decode()
    assert "data-travel-notice" not in other


def test_a_chosen_place_an_answer_and_the_list_of_countries_all_warn(client, places):
    preview = client.get(reverse("place_preview"), {"destination": "UA:kyiv"}).content.decode()
    answer = client.get(reverse("ask"), {"about": "holidays", "place": "UA:kyiv"}).content.decode()
    explore = client.get(reverse("explore")).content.decode()

    assert WARNING in preview
    assert WARNING in answer
    assert "No day off right now" in answer
    assert WARNING in explore


def test_no_page_offers_the_country_to_somebody_who_did_not_ask(places):
    def option(token: str, currency: str) -> PlaceOption:
        return PlaceOption(token, currency, {})

    suggested = suggest_places(
        option("PL:warsaw", "PLN"),
        [option("UA:kyiv", "UAH"), option("CZ:prague", "CZK"), option("DE:berlin", "EUR")],
        home_country="FI",
        home_currency="EUR",
        units_per_home=Decimal("4.3"),
    )
    assert "UA:kyiv" not in {item.place.token for item in suggested}

    first = date(2026, 1, 1)
    assert "UA" not in {daily_trip(first + timedelta(days=day)).country.iso2 for day in range(60)}

    for collection in build_explore_collections(item_limit=12):
        if collection.kind is ExploreCollectionKind.CURRENCY_STORIES:
            continue
        for item in collection.items:
            assert all(may_be_suggested(code) for code in item.country_codes)


def test_the_order_of_cities_names_the_city_it_leaves_out(client, monkeypatch, places):
    rates = defaultdict(lambda: Decimal(10), EUR=Decimal(1))
    monkeypatch.setattr("apps.exchange.tests.test_usual_day._RATES", rates)
    monkeypatch.setattr("apps.exchange.views.build_latest_quote_gateway", Gateway)

    def order(home: str) -> str:
        response = client.get(reverse("where_further"), {"home": home, "item": "meal"})
        assert response.context["where"] is not None
        return response.content.decode()

    assert "at war, and we do not suggest going there: Kyiv, Lviv, Odesa" in order("FI:helsinki")
    # Somebody who lives there still compares the cities of the country with home.
    assert "we do not suggest going there" not in order("UA:kyiv")


def test_a_saved_trip_says_that_holidays_are_working_days(places):
    ukraine = Country.objects.get(iso2="UA")
    first = timezone.localdate() + timedelta(days=5)
    scenario = SavedScenario(
        destination_country=ukraine, travel_start_date=first, travel_end_date=first
    )

    holidays = build_trip_holidays(scenario, as_of=timezone.localdate())

    assert holidays is not None
    assert "ordinary working days" in holidays["text"]
    assert holidays["facts"] is None


def test_a_missing_holiday_list_is_expected_during_martial_law(places):
    ukraine = Country.objects.get(iso2="UA")
    assert missing_holiday_years([ukraine], today=timezone.localdate()) == ()
