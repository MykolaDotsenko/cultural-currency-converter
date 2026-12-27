"""Source-trust, user-visible and fail-closed contract for country money guides."""

from __future__ import annotations

import html
from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.countries.main_city import MAIN_CITIES
from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.culture.country_profile import (
    build_country_money_profile,
    build_country_money_profile_component,
)
from apps.culture.models import EconomicObservation, PublicHolidayObservation, TypicalPrice


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def reviewed_country_data(db):
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())


@pytest.mark.django_db
def test_country_guide_reuses_canonical_current_currency_and_evidence(reviewed_country_data):
    profile = build_country_money_profile(country_code="jp", as_of=date(2026, 10, 9))
    assert profile is not None
    assert profile.country_name == "Japan"
    assert profile.currency_code == "JPY"
    assert profile.payment is not None
    assert profile.prices
    assert all(item.currency_code == "JPY" for item in profile.prices)
    result = build_country_money_profile_component(profile)
    assert result["payment"]["source_url"].startswith("https://")
    assert result["prices"]
    assert all(item["source_url"].startswith("https://") for item in result["prices"])
    converter_query = parse_qs(urlparse(result["converter_url"]).query)
    assert converter_query["destination_country"] == ["JP"]
    assert converter_query["destination_currency"] == ["JPY"]
    assert parse_qs(urlparse(result["budget_url"]).query)["destination"] == ["JP"]
    assert parse_qs(urlparse(result["compare_url"]).query)["left_destination"] == ["JP"]


@pytest.mark.django_db
def test_country_guide_never_promotes_city_price_into_national_average(reviewed_country_data):
    profile = build_country_money_profile(country_code="JP", as_of=date(2026, 10, 9))
    assert profile is not None
    component = build_country_money_profile_component(profile)
    for raw, displayed in zip(profile.prices, component["prices"], strict=True):
        assert displayed["is_national"] is (not bool(raw.city or raw.city_slug))
        assert displayed["scope"] == raw.scope_label
    city_rows = [row for row in component["prices"] if not row["is_national"]]
    assert city_rows
    assert all("Tokyo" in row["scope"] for row in city_rows)
    assert component["reviewed_cities"][0] == {
        "name": "Tokyo",
        "profile_url": reverse("city_money_profile", args=("JP", "tokyo")),
    }


@pytest.mark.django_db
def test_country_guide_renders_macro_and_holiday_evidence_without_external_fx(
    client, reviewed_country_data
):
    # The seed brings real figures and holidays; this test needs its own.
    EconomicObservation.objects.all().delete()
    PublicHolidayObservation.objects.all().delete()
    country = Country.objects.get(iso2="JP")
    EconomicObservation.objects.create(
        country=country,
        source="world_bank",
        indicator="inflation_yoy",
        category="all_items",
        value=Decimal("2.3"),
        unit="percent",
        period_start=date(2026, 1, 1),
        frequency="annual",
        observation_status="unknown",
        source_dataset="FP.CPI.TOTL.ZG",
        source_name="World Bank",
        source_url="https://example.org/japan-economy",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )
    PublicHolidayObservation.objects.create(
        country=country,
        date=date(2026, 10, 16),
        name="Reviewed country holiday",
        national_holiday=True,
        subdivision_codes=[],
        holiday_types=["Public"],
        source_name="Holiday source",
        source_url="https://example.org/japan-holidays",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )
    with (
        patch("apps.culture.country_profile.timezone.localdate", return_value=date(2026, 10, 9)),
        patch("apps.exchange.views.build_latest_quote_gateway") as gateway_factory,
    ):
        response = client.get(reverse("country_money_profile", args=("JP",)))
    assert response.status_code == 200
    assert b"Money in Japan" in response.content
    assert b"2.3%" in response.content
    assert b">World Bank</a>" in response.content
    assert b"Reviewed country holiday" in response.content
    assert b">Holiday source</a>" in response.content
    assert b"Regions and cities can have their own" in response.content
    assert b"This guide does not show a live rate." in response.content
    gateway_factory.assert_not_called()


@pytest.mark.django_db
def test_country_guide_excludes_stale_economy_and_non_national_holidays(
    client, reviewed_country_data
):
    EconomicObservation.objects.all().delete()
    PublicHolidayObservation.objects.all().delete()
    country = Country.objects.get(iso2="JP")
    EconomicObservation.objects.create(
        country=country,
        source="world_bank",
        indicator="inflation_yoy",
        category="all_items",
        value=Decimal("99.9"),
        unit="percent",
        period_start=date(2018, 1, 1),
        frequency="annual",
        observation_status="unknown",
        source_dataset="old",
        source_name="World Bank",
        source_url="https://example.org/old",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )
    PublicHolidayObservation.objects.create(
        country=country,
        date=date(2026, 10, 16),
        name="Regional-only day",
        national_holiday=False,
        subdivision_codes=["JP-01"],
        holiday_types=["Public"],
        source_name="Holiday source",
        source_url="https://example.org/regional",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )
    with patch(
        "apps.culture.country_profile.timezone.localdate",
        return_value=date(2026, 10, 9),
    ):
        response = client.get(reverse("country_money_profile", args=("JP",)))
    assert response.status_code == 200
    assert b"99.9%" not in response.content
    assert b"Regional-only day" not in response.content
    assert b"country-profile-economy-title" not in response.content
    assert b"country-profile-calendar-title" not in response.content


@pytest.mark.django_db
def test_country_guide_does_not_publish_unknown_or_unreviewed_context(
    client, reviewed_country_data
):
    assert client.get(reverse("country_money_profile", args=("ZZ",))).status_code == 404
    country = Country.objects.create(iso2="XZ", iso3="XZZ", name="Example unreviewed")
    currency = Currency.objects.get(code="EUR")
    CountryCurrency.objects.create(
        country=country,
        currency=currency,
        is_primary=True,
        source="test",
    )
    assert client.get(reverse("country_money_profile", args=("XZ",))).status_code == 404


@pytest.mark.django_db
def test_explore_country_card_and_region_link_to_reviewed_country_guide(
    client, reviewed_country_data
):
    response = client.get(reverse("explore"))
    assert response.status_code == 200
    href = reverse("country_money_profile", args=("JP",))
    assert f'<a href="{href}">Japan</a>'.encode() in response.content


@pytest.mark.django_db
def test_country_guide_links_only_reviewed_canonical_city_evidence(client, reviewed_country_data):
    with patch("apps.exchange.views.build_latest_quote_gateway") as fx_gateway:
        response = client.get(reverse("country_money_profile", args=("JP",)))
    assert response.status_code == 200
    city_url = reverse("city_money_profile", args=("JP", "tokyo"))
    assert city_url.encode() in response.content
    assert b"City money guides" in response.content
    assert b"A city guide shows the prices of that city first" in response.content
    assert client.get(city_url).status_code == 200
    fx_gateway.assert_not_called()


@pytest.mark.django_db
def test_country_guide_links_no_city_without_its_own_price(reviewed_country_data):
    japan = Country.objects.get(iso2="JP")
    City.objects.create(country=japan, slug="nikko", name="Nikko")
    # Neither a national price nor a price that is not published makes a city guide.
    TypicalPrice.objects.filter(city_ref__slug="osaka").update(is_published=False)

    profile = build_country_money_profile(country_code="JP", as_of=date(2026, 12, 24))

    assert profile is not None
    assert profile.cities == (
        ("tokyo", "Tokyo"),
        ("fukuoka", "Fukuoka"),
        ("hiroshima", "Hiroshima"),
        ("kyoto", "Kyoto"),
        ("nara", "Nara"),
        ("sapporo", "Sapporo"),
    )


@pytest.mark.django_db
def test_country_guide_takes_city_prices_from_its_main_city_and_links_the_others(
    reviewed_country_data,
):
    profile = build_country_money_profile(country_code="JP", as_of=date(2026, 12, 24))

    assert profile is not None
    assert {price.city_slug for price in profile.prices} == {"", "tokyo"}
    links = build_country_money_profile_component(profile)["reviewed_cities"]
    assert [link["name"] for link in links] == [
        "Tokyo",
        "Fukuoka",
        "Hiroshima",
        "Kyoto",
        "Nara",
        "Osaka",
        "Sapporo",
    ]
    assert links[0]["profile_url"] == reverse("city_money_profile", args=("JP", "tokyo"))


@pytest.mark.django_db
def test_every_country_with_several_cities_names_its_main_one(reviewed_country_data):
    several = [
        country.iso2
        for country in Country.objects.prefetch_related("cities")
        if country.cities.filter(is_active=True).count() > 1
    ]

    assert sorted(MAIN_CITIES) == sorted(several)
    for code, slug in MAIN_CITIES.items():
        assert City.objects.filter(country__iso2=code, slug=slug, is_active=True).exists()


@pytest.mark.django_db
def test_country_guide_does_not_link_deactivated_city_price_history(reviewed_country_data):
    city = City.objects.get(country__iso2="JP", slug="tokyo")
    city.is_active = False
    city.save(update_fields=("is_active",))

    profile = build_country_money_profile(country_code="JP", as_of=date(2026, 10, 9))
    assert profile is not None
    assert any(price.city_slug == "tokyo" for price in profile.prices)
    assert "tokyo" not in dict(profile.cities)
    component = build_country_money_profile_component(profile)
    assert all(link["name"] != "Tokyo" for link in component["reviewed_cities"])


@pytest.mark.django_db
def test_country_guide_evidence_map_has_only_real_targets_without_fx(client, reviewed_country_data):
    from html.parser import HTMLParser

    class GuideMapParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = set()
            self.links = []

        def handle_starttag(self, tag, attrs):
            data = dict(attrs)
            if "id" in data:
                self.ids.add(data["id"])
            if tag == "a" and data.get("class") == "qa-guide-map__link":
                self.links.append(data.get("href", ""))

    with patch("apps.exchange.views.build_latest_quote_gateway") as gateway_factory:
        response = client.get(reverse("country_money_profile", args=("JP",)))

    assert response.status_code == 200
    page = response.content.decode()
    assert 'data-guide-evidence-map="country"' in page
    parser = GuideMapParser()
    parser.feed(page)
    assert parser.links
    assert "#country-profile-payment-title" in parser.links
    assert "#country-profile-prices-title" in parser.links
    assert "#country-profile-next-title" in parser.links
    anchors = [link for link in parser.links if link.startswith("#")]
    assert all(link[1:] in parser.ids for link in anchors)
    # The one entry that leaves the page is the time machine, and it opens a real trip.
    (time_machine,) = set(parser.links) - set(anchors)
    assert client.get(html.unescape(time_machine)).status_code == 200
    gateway_factory.assert_not_called()


@pytest.mark.django_db
def test_country_guide_shows_its_landmark_with_credit(client, reviewed_country_data):
    body = client.get(reverse("country_money_profile", args=("JP",))).content.decode()

    assert body.count("data-landmark-cover") == 1
    assert "Mount Fuji" in body
    assert "CC BY-SA" in body


@pytest.mark.django_db
def test_country_guide_works_without_a_landmark(client, reviewed_country_data, monkeypatch):
    monkeypatch.setattr(
        "apps.culture.country_profile.country_scene_component", lambda _country_code: None
    )

    response = client.get(reverse("country_money_profile", args=("JP",)))

    assert response.status_code == 200
    assert b"data-landmark-cover" not in response.content
    assert b"Money in Japan" in response.content


@pytest.mark.django_db
def test_every_country_and_city_guide_opens(client, reviewed_country_data):
    guides = [
        reverse("country_money_profile", args=(iso2,))
        for iso2 in Country.objects.values_list("iso2", flat=True)
    ] + [
        reverse("city_money_profile", args=pair)
        for pair in City.objects.values_list("country__iso2", "slug")
    ]
    assert len(guides) >= 60
    for url in guides:
        response = client.get(url)
        assert response.status_code == 200, url
