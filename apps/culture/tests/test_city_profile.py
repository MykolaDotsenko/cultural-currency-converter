from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.common.presentation.media_view_models import ImageViewModel
from apps.countries.models import City, Country
from apps.culture.city_profile import build_city_money_profile, build_city_money_profile_component
from apps.culture.models import (
    EconomicObservation,
    PublicHolidayObservation,
    TypicalPrice,
    TypicalPriceCategory,
    TypicalPriceConfidence,
    TypicalPriceSourceClass,
    TypicalPriceUnit,
)


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    # Python-only CI deliberately does not build frontend assets. This mirrors
    # the existing Explore view-test harness while browser CI exercises the
    # production Vite bundle separately.
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def seeded_city_context(db):
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())


@pytest.mark.django_db
def test_city_money_profile_reuses_canonical_context_and_current_currency(seeded_city_context):
    profile = build_city_money_profile(
        country_code="jp",
        city_slug="TOKYO",
        as_of=date(2026, 12, 24),
    )

    assert profile is not None
    assert profile.scope_label == "Tokyo, Japan"
    assert profile.currency_code == "JPY"
    assert profile.currency_name == "Japanese yen"
    assert profile.direct_price_count == 6
    assert profile.national_fallback_count == 1
    assert profile.earliest_price_observed_at == date(2026, 7, 1)
    assert profile.latest_price_observed_at == date(2026, 12, 23)
    assert {price.category for price in profile.prices} == {
        TypicalPriceCategory.COFFEE,
        TypicalPriceCategory.CASUAL_MEAL,
        TypicalPriceCategory.TRANSIT,
        TypicalPriceCategory.GROCERIES,
        TypicalPriceCategory.BURGER,
        TypicalPriceCategory.MUSEUM,
        TypicalPriceCategory.TAXI,
    }
    assert all(price.currency_code == "JPY" for price in profile.prices)
    assert profile.payment is not None
    assert profile.payment.source_url.startswith("https://")


@pytest.mark.django_db
def test_city_money_profile_keeps_national_fallback_explicit(seeded_city_context):
    tokyo = City.objects.get(country__iso2="JP", slug="tokyo")
    jpy = TypicalPrice.objects.filter(country__iso2="JP", currency__code="JPY").first().currency

    TypicalPrice.objects.filter(
        city_ref=tokyo,
        category=TypicalPriceCategory.GROCERIES,
    ).delete()
    TypicalPrice.objects.create(
        country=tokyo.country,
        category=TypicalPriceCategory.GROCERIES,
        unit=TypicalPriceUnit.BASKET,
        label="Japan grocery basket",
        amount_low=Decimal("1500"),
        amount_high=Decimal("2200"),
        currency=jpy,
        source_name="National reviewed source",
        source_url="https://example.org/japan-groceries",
        observed_at=date(2026, 12, 24),
        verified_at=timezone.now(),
        source_class=TypicalPriceSourceClass.APPROXIMATE_CONTEXTUAL,
        confidence=TypicalPriceConfidence.MEDIUM,
        display_order=40,
        is_published=True,
    )

    profile = build_city_money_profile(
        country_code="JP",
        city_slug="tokyo",
        as_of=date(2026, 12, 24),
    )

    assert profile is not None
    assert profile.direct_price_count == 5
    assert profile.national_fallback_count == 2
    fallback = next(
        price for price in profile.prices if price.category == TypicalPriceCategory.GROCERIES
    )
    assert fallback.city_slug == ""
    assert fallback.scope_label == "Japan, whole country"

    component = build_city_money_profile_component(profile)
    assert component["theme"] == "jp"
    fallback_component = next(price for price in component["prices"] if not price["is_city_scope"])
    assert fallback_component["scope"] == "Japan, whole country"
    assert component["has_national_fallback"] is True


@pytest.mark.django_db
def test_city_money_profile_requires_direct_city_evidence(seeded_city_context):
    japan = Country.objects.get(iso2="JP")
    City.objects.create(country=japan, slug="nara", name="Nara")

    profile = build_city_money_profile(
        country_code="JP",
        city_slug="nara",
        as_of=date(2026, 12, 24),
    )

    assert profile is None


@pytest.mark.django_db
def test_city_profile_action_handoffs_preserve_canonical_scope(seeded_city_context):
    profile = build_city_money_profile(
        country_code="JP",
        city_slug="tokyo",
        as_of=date(2026, 12, 24),
    )
    assert profile is not None

    component = build_city_money_profile_component(profile)
    converter = urlparse(str(component["converter_url"]))
    converter_query = parse_qs(converter.query)
    assert converter.path == reverse("converter")
    assert converter_query["destination_country"] == ["JP"]
    assert converter_query["destination_currency"] == ["JPY"]
    assert converter_query["destination_city_slug"] == ["tokyo"]

    budget = urlparse(str(component["budget_url"]))
    assert budget.path == reverse("destination_mode")
    assert parse_qs(budget.query)["destination"] == ["JP:tokyo"]

    compare = urlparse(str(component["compare_url"]))
    assert compare.path == reverse("destination_comparison")
    assert parse_qs(compare.query)["left_destination"] == ["JP:tokyo"]
    assert component["saved_url"] == reverse("saved_state")


@pytest.mark.django_db
def test_city_money_profile_view_renders_reviewed_scope_without_fx(client, seeded_city_context):
    response = client.get(reverse("city_money_profile", args=("JP", "tokyo")))

    assert response.status_code == 200
    assert b"Tokyo, Japan" in response.content
    assert b"Japanese yen" in response.content
    assert b"As of " in response.content
    assert b"Tokyo Metro regular ticket" in response.content
    assert b"No live rate" in response.content
    assert b"no ranking" in response.content
    assert b"Convert for Tokyo" in response.content
    # The country landmark was not photographed in Tokyo; the page shows the city itself.
    assert b"Shibuya Crossing, Tokyo" in response.content
    assert b"Mount Fuji" not in response.content


@pytest.mark.django_db
def test_city_money_profile_shows_only_a_landmark_of_that_city(client, seeded_city_context):
    paris = client.get(reverse("city_money_profile", args=("FR", "paris"))).content.decode()

    assert "data-landmark-cover" in paris
    assert "Eiffel Tower, Paris" in paris
    assert "https://commons.wikimedia.org/wiki/File:" in paris


@pytest.mark.django_db
def test_city_money_profile_uses_managed_social_preview_metadata(client, seeded_city_context):
    image = ImageViewModel(
        src="/media/tokyo-social.webp",
        ratio="16 / 9",
        alt="Tokyo reviewed money context.",
        decorative=False,
        kind="contemporary_photo",
        label="Tokyo social preview",
        width=1600,
        height=900,
    )

    with patch(
        "apps.culture.views.select_media_for_display",
        return_value=SimpleNamespace(image=image),
    ):
        response = client.get(reverse("city_money_profile", args=("JP", "tokyo")))

    assert response.status_code == 200
    assert b'property="og:image"' in response.content
    trail = response.content.decode().split('<script type="application/ld+json">')[1]
    steps = json.loads(trail.split("</script>")[0])["itemListElement"]
    assert [step["position"] for step in steps] == [1, 2, 3]
    assert steps[-1]["item"].endswith(response.request["PATH_INFO"])
    assert b"http://testserver/media/tokyo-social.webp" in response.content
    assert b'name="twitter:card" content="summary_large_image"' in response.content


@pytest.mark.django_db
def test_city_money_profile_view_404s_for_unknown_or_unreviewed_city(client, seeded_city_context):
    unknown = client.get(reverse("city_money_profile", args=("JP", "does-not-exist")))
    assert unknown.status_code == 404

    japan = Country.objects.get(iso2="JP")
    City.objects.create(country=japan, slug="nara", name="Nara")
    unreviewed = client.get(reverse("city_money_profile", args=("JP", "nara")))
    assert unreviewed.status_code == 404


@pytest.mark.django_db
def test_explore_city_card_links_to_city_money_profile(client, seeded_city_context):
    response = client.get(reverse("explore"))

    assert response.status_code == 200
    assert reverse("city_money_profile", args=("JP", "tokyo")).encode() in response.content
    assert b"Tokyo" in response.content
    assert b"JPY" in response.content
    assert b'data-country-theme="jp"' in response.content
    assert b"Convert" in response.content


@pytest.mark.django_db
def test_city_profile_budget_and_compare_handoffs_prefill_city(client, seeded_city_context):
    destination = client.get(reverse("destination_mode"), {"destination": "JP:tokyo"})
    assert destination.status_code == 200
    assert b'<option value="JP:tokyo" selected>' in destination.content

    comparison = client.get(
        reverse("destination_comparison"),
        {"left_destination": "JP:tokyo"},
    )
    assert comparison.status_code == 200
    assert b'<option value="JP:tokyo" selected>' in comparison.content


@pytest.mark.django_db
def test_city_profile_exposes_reviewed_national_economy_and_holidays_without_fx(
    client, seeded_city_context
):
    # The seed brings real figures and holidays; this test needs its own.
    EconomicObservation.objects.all().delete()
    PublicHolidayObservation.objects.all().delete()
    japan = Country.objects.get(iso2="JP")
    EconomicObservation.objects.create(
        country=japan,
        source="world_bank",
        indicator="inflation_yoy",
        category="all_items",
        value=Decimal("2.5"),
        unit="percent",
        period_start=date(2026, 1, 1),
        frequency="annual",
        observation_status="unknown",
        source_dataset="FP.CPI.TOTL.ZG",
        source_name="World Bank",
        source_url="https://example.org/japan-inflation",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )
    PublicHolidayObservation.objects.create(
        country=japan,
        date=date(2026, 10, 15),
        name="Reviewed national holiday",
        national_holiday=True,
        subdivision_codes=[],
        holiday_types=["Public"],
        source_name="Holiday source",
        source_url="https://example.org/japan-calendar",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )

    profile = build_city_money_profile(
        country_code="JP", city_slug="tokyo", as_of=date(2026, 10, 8)
    )
    assert profile is not None
    assert profile.economic is not None
    assert profile.calendar is not None
    component = build_city_money_profile_component(profile)
    assert component["economic"]["inflation"]["value_text"] == "+2.5%"
    assert component["calendar"]["upcoming"][0]["name"] == "Reviewed national holiday"

    with (
        patch("apps.culture.city_profile.timezone.localdate", return_value=date(2026, 10, 8)),
        patch("apps.exchange.providers.frankfurter.FrankfurterProvider") as fx_provider,
    ):
        response = client.get(reverse("city_money_profile", args=("JP", "tokyo")))

    assert response.status_code == 200
    assert b"Figures for the whole country, not prices in this city" in response.content
    assert b"Change in prices over a year" in response.content
    assert b"2.5%" in response.content
    assert b"Reviewed national holiday" in response.content
    assert b"The next public holidays in Tokyo" in response.content
    assert b">World Bank</a>" in response.content
    assert response.content.count(b"data-fact-list") == 2
    assert b">Holiday source</a>" in response.content
    fx_provider.assert_not_called()


@pytest.mark.django_db
def test_city_profile_does_not_show_stale_macro_or_regional_holidays(client, seeded_city_context):
    EconomicObservation.objects.all().delete()
    PublicHolidayObservation.objects.all().delete()
    japan = Country.objects.get(iso2="JP")
    EconomicObservation.objects.create(
        country=japan,
        source="world_bank",
        indicator="inflation_yoy",
        category="all_items",
        value=Decimal("9.9"),
        unit="percent",
        period_start=date(2020, 1, 1),
        frequency="annual",
        observation_status="unknown",
        source_dataset="stale",
        source_name="World Bank",
        source_url="https://example.org/old-economy",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )
    PublicHolidayObservation.objects.create(
        country=japan,
        date=date(2026, 10, 15),
        name="Regional only",
        national_holiday=False,
        subdivision_codes=["JP-01"],
        holiday_types=["Public"],
        source_name="Holiday source",
        source_url="https://example.org/regional",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        is_published=True,
    )
    profile = build_city_money_profile(
        country_code="JP", city_slug="tokyo", as_of=date(2026, 10, 8)
    )
    assert profile is not None
    assert profile.economic is None
    assert profile.calendar is None
    with patch("apps.culture.city_profile.timezone.localdate", return_value=date(2026, 10, 8)):
        response = client.get(reverse("city_money_profile", args=("JP", "tokyo")))
    assert response.status_code == 200
    assert b"Regional only" not in response.content
    assert b"9.9%" not in response.content
    assert b"city-profile-calendar-title" not in response.content
    assert b"city-profile-economic-title" not in response.content


@pytest.mark.django_db
def test_city_guide_evidence_map_only_links_to_rendered_headings_without_fx(
    client, seeded_city_context
):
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
        response = client.get(reverse("city_money_profile", args=("JP", "tokyo")))

    assert response.status_code == 200
    page = response.content.decode()
    assert 'data-guide-evidence-map="city"' in page
    parser = GuideMapParser()
    parser.feed(page)
    assert "#city-profile-evidence-title" in parser.links
    assert "#city-profile-payment-title" in parser.links
    assert "#city-profile-next-title" in parser.links
    assert all(link.startswith("#") and link[1:] in parser.ids for link in parser.links)
    gateway_factory.assert_not_called()
