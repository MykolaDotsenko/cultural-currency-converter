from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.countries.models import City
from apps.culture.city_health import CITY_COVERAGE_CORE_CATEGORIES, build_city_coverage_health
from apps.culture.currency_story_seed import load_currency_stories
from apps.culture.explore import EXPLORE_DESTINATION_LIMIT, build_explore_destinations
from apps.culture.models import (
    CulturalProfile,
    StoryMoment,
    StoryMomentStatus,
    TypicalPrice,
    TypicalPriceCategory,
    TypicalPriceConfidence,
    TypicalPriceSourceClass,
)
from apps.culture.payment_seed import PAYMENT_PROFILE_COUNTRIES
from apps.culture.services import build_destination_context


@pytest.mark.django_db
def test_story_seed_requires_reference_data_first():
    with pytest.raises(CommandError, match="seed_reference_data"):
        call_command("seed_story_data")


@pytest.mark.django_db
def test_story_seed_is_reviewed_published_and_idempotent():
    call_command("seed_reference_data", stdout=StringIO())

    first = StringIO()
    call_command("seed_story_data", stdout=first)
    second = StringIO()
    call_command("seed_story_data", stdout=second)

    currency_stories = len(load_currency_stories())
    assert StoryMoment.objects.count() == 5 + currency_stories
    assert StoryMoment.objects.exclude(status=StoryMomentStatus.PUBLISHED).count() == 0
    assert f"created={currency_stories}, existing=0" in first.getvalue()
    assert f"created=0, existing={currency_stories}" in second.getvalue()
    assert "created=5, existing=0" in first.getvalue()
    assert "created=0, existing=5" in second.getvalue()

    euro_cash = StoryMoment.objects.get(external_id="curated:fi-euro-cash-changeover")
    assert euro_cash.source_name == "European Commission"
    assert euro_cash.countries.filter(iso2="FI").exists()
    assert euro_cash.currencies.filter(code="EUR").exists()


@pytest.mark.django_db
def test_destination_context_seed_requires_reference_data_first():
    with pytest.raises(CommandError, match="seed_reference_data"):
        call_command("seed_destination_context")


@pytest.mark.django_db
def test_destination_context_seed_is_sourced_and_idempotent():
    call_command("seed_reference_data", stdout=StringIO())

    first = StringIO()
    call_command("seed_destination_context", stdout=first)
    second = StringIO()
    call_command("seed_destination_context", stdout=second)

    profile = CulturalProfile.objects.get(country__iso2="JP")
    prices = TypicalPrice.objects.filter(
        country__iso2="JP",
        observed_at=date(2026, 9, 21),
    ).order_by("display_order")

    assert profile.is_published is True
    assert profile.source_name == "Japan National Tourism Organization (JNTO)"
    assert profile.source_url.startswith("https://www.japan.travel/")
    assert prices.count() == 3
    assert list(prices.values_list("category", flat=True)) == [
        TypicalPriceCategory.COFFEE,
        TypicalPriceCategory.CASUAL_MEAL,
        TypicalPriceCategory.TRANSIT,
    ]

    transit = prices.get(category=TypicalPriceCategory.TRANSIT)
    assert transit.city == "Tokyo"
    assert transit.city_ref is not None
    assert transit.city_ref.slug == "tokyo"
    assert transit.city_ref.name == "Tokyo"
    assert transit.amount_low == 180
    assert transit.amount_high == 330
    assert transit.currency.code == "JPY"
    assert transit.source_name == "Tokyo Metro"
    assert transit.source_url.startswith("https://www.tokyometro.jp/")

    assert "created=4, existing=0" in first.getvalue()
    assert "created=0, existing=4" in second.getvalue()


@pytest.mark.django_db
def test_curated_city_wave_one_has_deep_canonical_core_coverage():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    expected = {
        ("FI", "helsinki"): ("Helsinki", "EUR"),
        ("FI", "turku"): ("Turku", "EUR"),
        ("SE", "stockholm"): ("Stockholm", "SEK"),
        ("DK", "copenhagen"): ("Copenhagen", "DKK"),
        ("NO", "oslo"): ("Oslo", "NOK"),
        ("DE", "berlin"): ("Berlin", "EUR"),
    }

    for (country_code, city_slug), (city_name, currency_code) in expected.items():
        city = City.objects.get(country__iso2=country_code, slug=city_slug)
        assert city.name == city_name
        assert city.is_active is True

        prices = TypicalPrice.objects.filter(
            city_ref=city, is_published=True, category__in=CITY_COVERAGE_CORE_CATEGORIES
        )
        assert prices.count() == 4
        assert set(prices.values_list("category", flat=True)) == set(CITY_COVERAGE_CORE_CATEGORIES)
        assert set(prices.values_list("currency__code", flat=True)) == {currency_code}
        assert set(prices.values_list("city", flat=True)) == {city_name}
        assert all(price.source_url.startswith("https://") for price in prices)
        assert all(price.observed_at == date(2026, 10, 1) for price in prices)
        assert all(price.verified_at is not None for price in prices)
        assert all(price.amount_low > 0 for price in prices)

        report = build_city_coverage_health(
            as_of=date(2026, 10, 1),
            country_code=country_code,
            city_slug=city_slug,
        )
        assert len(report) == 1
        assert report[0].fresh_categories == CITY_COVERAGE_CORE_CATEGORIES
        assert report[0].stale_categories == ()
        assert report[0].national_fallback_categories == ()
        assert report[0].provenance_gap_categories == ()
        assert report[0].coverage_score == 100


@pytest.mark.django_db
def test_curated_city_wave_one_preserves_source_trust_classes():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    wave_prices = TypicalPrice.objects.filter(
        category__in=CITY_COVERAGE_CORE_CATEGORIES,
        city_ref__country__iso2__in={"FI", "SE", "DK", "NO", "DE"},
        city_ref__slug__in={"helsinki", "turku", "stockholm", "copenhagen", "oslo", "berlin"},
        is_published=True,
    )
    assert wave_prices.count() == 24

    transit = wave_prices.filter(category=TypicalPriceCategory.TRANSIT)
    contextual = wave_prices.exclude(category=TypicalPriceCategory.TRANSIT)

    assert transit.count() == 6
    assert contextual.count() == 18
    assert set(transit.values_list("source_class", flat=True)) == {
        TypicalPriceSourceClass.AUTHORITATIVE
    }
    assert set(transit.values_list("confidence", flat=True)) == {TypicalPriceConfidence.HIGH}
    assert set(contextual.values_list("source_class", flat=True)) == {
        TypicalPriceSourceClass.APPROXIMATE_CONTEXTUAL
    }
    assert set(contextual.values_list("confidence", flat=True)) == {TypicalPriceConfidence.MEDIUM}


@pytest.mark.django_db
def test_curated_city_wave_one_keeps_reviewed_price_ranges_stable():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    expected_ranges = {
        ("FI", "helsinki", TypicalPriceCategory.COFFEE): ("3.00", "5.70"),
        ("FI", "helsinki", TypicalPriceCategory.CASUAL_MEAL): ("13.70", "25.00"),
        ("FI", "helsinki", TypicalPriceCategory.TRANSIT): ("3.30", "3.50"),
        ("FI", "helsinki", TypicalPriceCategory.GROCERIES): ("5.29", "14.30"),
        ("FI", "turku", TypicalPriceCategory.COFFEE): ("3.00", "5.00"),
        ("FI", "turku", TypicalPriceCategory.CASUAL_MEAL): ("13.00", "25.00"),
        ("FI", "turku", TypicalPriceCategory.TRANSIT): ("3.15", None),
        ("FI", "turku", TypicalPriceCategory.GROCERIES): ("7.37", "10.88"),
        ("SE", "stockholm", TypicalPriceCategory.COFFEE): ("39.00", "75.00"),
        ("SE", "stockholm", TypicalPriceCategory.CASUAL_MEAL): ("129.00", "283.30"),
        ("SE", "stockholm", TypicalPriceCategory.TRANSIT): ("43.00", None),
        ("SE", "stockholm", TypicalPriceCategory.GROCERIES): ("93.00", "205.00"),
        ("DK", "copenhagen", TypicalPriceCategory.COFFEE): ("30.00", "60.00"),
        ("DK", "copenhagen", TypicalPriceCategory.CASUAL_MEAL): ("90.00", "300.00"),
        ("DK", "copenhagen", TypicalPriceCategory.TRANSIT): ("24.00", None),
        ("DK", "copenhagen", TypicalPriceCategory.GROCERIES): ("55.00", "134.34"),
        ("NO", "oslo", TypicalPriceCategory.COFFEE): ("38.17", "80.00"),
        ("NO", "oslo", TypicalPriceCategory.CASUAL_MEAL): ("148.92", "300.00"),
        ("NO", "oslo", TypicalPriceCategory.TRANSIT): ("46.00", None),
        ("NO", "oslo", TypicalPriceCategory.GROCERIES): ("96.40", "218.00"),
        ("DE", "berlin", TypicalPriceCategory.COFFEE): ("2.50", "5.00"),
        ("DE", "berlin", TypicalPriceCategory.CASUAL_MEAL): ("10.00", "30.00"),
        ("DE", "berlin", TypicalPriceCategory.TRANSIT): ("4.00", None),
        ("DE", "berlin", TypicalPriceCategory.GROCERIES): ("5.94", "15.12"),
    }

    actual = {}
    for price in TypicalPrice.objects.filter(
        category__in=CITY_COVERAGE_CORE_CATEGORIES,
        city_ref__isnull=False,
        city_ref__country__iso2__in={"FI", "SE", "DK", "NO", "DE"},
    ).select_related("country", "city_ref"):
        actual[(price.country.iso2, price.city_ref.slug, price.category)] = (
            format(price.amount_low, ".2f"),
            format(price.amount_high, ".2f") if price.amount_high is not None else None,
        )

    assert actual == expected_ranges


@pytest.mark.django_db
def test_curated_city_wave_one_flows_through_destination_context_without_fallback():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    context = build_destination_context(
        country_code="FI",
        city_slug="helsinki",
        converted_amount=Decimal("100.00"),
        quote_currency="EUR",
        as_of=date(2026, 10, 1),
        price_limit=4,
    )

    assert context is not None
    assert context.city_slug == "helsinki"
    assert context.city_name == "Helsinki"
    assert tuple(price.category for price in context.prices) == CITY_COVERAGE_CORE_CATEGORIES
    assert all(price.city_slug == "helsinki" for price in context.prices)


@pytest.mark.django_db
def test_destination_context_seed_reports_city_wave_idempotency():
    call_command("seed_reference_data", stdout=StringIO())

    first = StringIO()
    call_command("seed_destination_context", stdout=first)
    second = StringIO()
    call_command("seed_destination_context", stdout=second)

    assert "City price wave 1 is ready: created=24, existing=0." in first.getvalue()
    assert "City price wave 1 is ready: created=0, existing=24." in second.getvalue()


@pytest.mark.django_db
def test_curated_city_wave_two_has_deep_canonical_core_coverage():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    expected = {
        ("JP", "tokyo"): ("Tokyo", "JPY"),
        ("SG", "singapore"): ("Singapore", "SGD"),
        ("CA", "toronto"): ("Toronto", "CAD"),
        ("NZ", "auckland"): ("Auckland", "NZD"),
    }

    for (country_code, city_slug), (city_name, currency_code) in expected.items():
        city = City.objects.get(country__iso2=country_code, slug=city_slug)
        assert city.name == city_name
        assert city.is_active is True

        prices = TypicalPrice.objects.filter(
            city_ref=city, is_published=True, category__in=CITY_COVERAGE_CORE_CATEGORIES
        )
        assert prices.count() == 4
        assert set(prices.values_list("category", flat=True)) == set(CITY_COVERAGE_CORE_CATEGORIES)
        assert set(prices.values_list("currency__code", flat=True)) == {currency_code}
        assert set(prices.values_list("city", flat=True)) == {city_name}
        assert all(price.source_url.startswith("https://") for price in prices)
        assert all(price.verified_at is not None for price in prices)
        assert all(price.amount_low > 0 for price in prices)

        report = build_city_coverage_health(
            as_of=date(2026, 10, 1),
            country_code=country_code,
            city_slug=city_slug,
        )
        assert len(report) == 1
        assert report[0].fresh_categories == CITY_COVERAGE_CORE_CATEGORIES
        assert report[0].stale_categories == ()
        assert report[0].national_fallback_categories == ()
        assert report[0].provenance_gap_categories == ()
        assert report[0].coverage_score == 100

    tokyo_transit = TypicalPrice.objects.get(
        city_ref__country__iso2="JP",
        city_ref__slug="tokyo",
        category=TypicalPriceCategory.TRANSIT,
    )
    assert tokyo_transit.source_name == "Tokyo Metro"
    assert tokyo_transit.observed_at == date(2026, 9, 21)


@pytest.mark.django_db
def test_curated_city_wave_two_preserves_source_trust_classes():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    wave_prices = TypicalPrice.objects.filter(
        category__in=CITY_COVERAGE_CORE_CATEGORIES,
        city_ref__country__iso2__in={"JP", "SG", "CA", "NZ"},
        city_ref__slug__in={"tokyo", "singapore", "toronto", "auckland"},
        is_published=True,
    )
    assert wave_prices.count() == 16

    transit = wave_prices.filter(category=TypicalPriceCategory.TRANSIT)
    contextual = wave_prices.exclude(category=TypicalPriceCategory.TRANSIT)

    assert transit.count() == 4
    assert contextual.count() == 12
    assert set(transit.values_list("source_class", flat=True)) == {
        TypicalPriceSourceClass.AUTHORITATIVE
    }
    assert set(transit.values_list("confidence", flat=True)) == {TypicalPriceConfidence.HIGH}
    assert set(contextual.values_list("source_class", flat=True)) == {
        TypicalPriceSourceClass.APPROXIMATE_CONTEXTUAL
    }
    assert set(contextual.values_list("confidence", flat=True)) == {TypicalPriceConfidence.MEDIUM}


@pytest.mark.django_db
def test_curated_city_wave_two_keeps_reviewed_price_ranges_stable():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    expected_ranges = {
        ("JP", "tokyo", TypicalPriceCategory.COFFEE): ("261.24", "900.00"),
        ("JP", "tokyo", TypicalPriceCategory.CASUAL_MEAL): ("800.00", "2000.00"),
        ("JP", "tokyo", TypicalPriceCategory.TRANSIT): ("180.00", "330.00"),
        ("JP", "tokyo", TypicalPriceCategory.GROCERIES): ("1280.00", "2248.00"),
        ("SG", "singapore", TypicalPriceCategory.COFFEE): ("4.23", "8.00"),
        ("SG", "singapore", TypicalPriceCategory.CASUAL_MEAL): ("7.00", "25.00"),
        ("SG", "singapore", TypicalPriceCategory.TRANSIT): ("1.28", "2.57"),
        ("SG", "singapore", TypicalPriceCategory.GROCERIES): ("8.46", "24.00"),
        ("CA", "toronto", TypicalPriceCategory.COFFEE): ("3.00", "8.00"),
        ("CA", "toronto", TypicalPriceCategory.CASUAL_MEAL): ("16.00", "39.00"),
        ("CA", "toronto", TypicalPriceCategory.TRANSIT): ("3.30", "3.35"),
        ("CA", "toronto", TypicalPriceCategory.GROCERIES): ("9.57", "25.99"),
        ("NZ", "auckland", TypicalPriceCategory.COFFEE): ("5.08", "8.00"),
        ("NZ", "auckland", TypicalPriceCategory.CASUAL_MEAL): ("20.00", "40.00"),
        ("NZ", "auckland", TypicalPriceCategory.TRANSIT): ("3.00", None),
        ("NZ", "auckland", TypicalPriceCategory.GROCERIES): ("13.94", "26.20"),
    }

    actual = {}
    for price in TypicalPrice.objects.filter(
        category__in=CITY_COVERAGE_CORE_CATEGORIES,
        city_ref__isnull=False,
        city_ref__country__iso2__in={"JP", "SG", "CA", "NZ"},
        city_ref__slug__in={"tokyo", "singapore", "toronto", "auckland"},
    ).select_related("country", "city_ref"):
        actual[(price.country.iso2, price.city_ref.slug, price.category)] = (
            format(price.amount_low, ".2f"),
            format(price.amount_high, ".2f") if price.amount_high is not None else None,
        )

    assert actual == expected_ranges


@pytest.mark.django_db
def test_curated_city_wave_two_flows_through_destination_context_without_fallback():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    context = build_destination_context(
        country_code="SG",
        city_slug="singapore",
        converted_amount=Decimal("100.00"),
        quote_currency="SGD",
        as_of=date(2026, 10, 1),
        price_limit=4,
    )

    assert context is not None
    assert context.city_slug == "singapore"
    assert context.city_name == "Singapore"
    assert tuple(price.category for price in context.prices) == CITY_COVERAGE_CORE_CATEGORIES
    assert all(price.city_slug == "singapore" for price in context.prices)


@pytest.mark.django_db
def test_destination_context_seed_reports_city_wave_two_idempotency():
    call_command("seed_reference_data", stdout=StringIO())

    first = StringIO()
    call_command("seed_destination_context", stdout=first)
    second = StringIO()
    call_command("seed_destination_context", stdout=second)

    assert "City price wave 2 is ready: created=15, existing=0." in first.getvalue()
    assert "City price wave 2 is ready: created=0, existing=15." in second.getvalue()


@pytest.mark.django_db
def test_wave_three_adds_only_official_city_transit_with_provenance():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    expected = {
        ("CH", "zurich"): ("Zurich", "CHF", Decimal("4.70")),
        ("PL", "warsaw"): ("Warsaw", "PLN", Decimal("4.40")),
    }
    for (country_code, slug), (name, currency_code, amount) in expected.items():
        city = City.objects.get(country__iso2=country_code, slug=slug)
        assert city.name == name
        prices = list(
            TypicalPrice.objects.filter(
                city_ref=city, is_published=True, observed_at=date(2026, 10, 10)
            )
        )
        assert len(prices) == 1
        price = prices[0]
        assert price.category == TypicalPriceCategory.TRANSIT
        assert price.currency.code == currency_code
        assert price.amount_low == amount
        assert price.amount_high is None
        assert price.source_class == TypicalPriceSourceClass.AUTHORITATIVE
        assert price.confidence == TypicalPriceConfidence.HIGH
        assert price.source_url.startswith("https://")
        assert price.observed_at == date(2026, 10, 10)

        health = build_city_coverage_health(
            as_of=date(2026, 10, 10),
            country_code=country_code,
            city_slug=slug,
        )
        assert len(health) == 1
        assert health[0].fresh_categories == (TypicalPriceCategory.TRANSIT,)
        assert health[0].coverage_score == 25
        assert health[0].provenance_gap_categories == ()


@pytest.mark.django_db
def test_wave_three_is_idempotent_and_does_not_invent_other_prices():
    call_command("seed_reference_data", stdout=StringIO())
    first = StringIO()
    second = StringIO()
    call_command("seed_destination_context", stdout=first)
    call_command("seed_destination_context", stdout=second)

    assert "wave 3 (official transit only) is ready: created=2, existing=0." in first.getvalue()
    assert "wave 3 (official transit only) is ready: created=0, existing=2." in second.getvalue()
    assert (
        TypicalPrice.objects.filter(
            city_ref__country__iso2__in={"CH", "PL"},
            city_ref__slug__in={"zurich", "warsaw"},
            observed_at=date(2026, 10, 10),
            is_published=True,
        ).count()
        == 2
    )

    for country, city in (("CH", "zurich"), ("PL", "warsaw")):
        context = build_destination_context(
            country_code=country,
            city_slug=city,
            converted_amount=Decimal("100"),
            quote_currency="CHF" if country == "CH" else "PLN",
            as_of=date(2026, 10, 10),
            price_limit=4,
        )
        assert context is not None
        assert [p.category for p in context.prices if p.city_slug == city] == [
            TypicalPriceCategory.TRANSIT
        ]


@pytest.mark.django_db
def test_paris_wave_adds_direct_core_coverage_with_its_own_review_date():
    call_command("seed_reference_data", stdout=StringIO())
    output = StringIO()
    call_command("seed_destination_context", stdout=output)

    assert "City price wave 4 (Paris) is ready: created=4, existing=0." in output.getvalue()
    prices = {
        price.category: price
        for price in TypicalPrice.objects.filter(
            city_ref__country__iso2="FR",
            city_ref__slug="paris",
            category__in=CITY_COVERAGE_CORE_CATEGORIES,
        )
    }
    assert set(prices) == set(CITY_COVERAGE_CORE_CATEGORIES)
    assert {price.observed_at for price in prices.values()} == {date(2026, 12, 22)}
    assert all("2026-10-01" not in price.notes for price in prices.values())
    transit = prices[TypicalPriceCategory.TRANSIT]
    assert (transit.amount_low, transit.amount_high) == (Decimal("2.55"), Decimal("2.60"))
    assert transit.source_class == TypicalPriceSourceClass.AUTHORITATIVE


@pytest.mark.django_db
def test_wave_five_gives_every_seeded_country_everyday_prices():
    call_command("seed_reference_data", stdout=StringIO())
    first = StringIO()
    second = StringIO()
    call_command("seed_destination_context", stdout=first)
    call_command("seed_destination_context", stdout=second)

    assert "City price wave 5 is ready: created=18, existing=0." in first.getvalue()
    assert "City price wave 5 is ready: created=0, existing=18." in second.getvalue()

    for country_code, slug, currency_code in (
        ("US", "new-york", "USD"),
        ("GB", "london", "GBP"),
        ("AU", "sydney", "AUD"),
        ("CH", "zurich", "CHF"),
        ("PL", "warsaw", "PLN"),
    ):
        prices = TypicalPrice.objects.filter(
            city_ref__country__iso2=country_code,
            city_ref__slug=slug,
            is_published=True,
            category__in=CITY_COVERAGE_CORE_CATEGORIES,
        ).select_related("currency")
        assert {price.category for price in prices} == set(CITY_COVERAGE_CORE_CATEGORIES)
        assert {price.currency.code for price in prices} == {currency_code}
        fares = [price for price in prices if price.category == TypicalPriceCategory.TRANSIT]
        assert len(fares) == 1
        # Only a fare read from the operator may be called authoritative.
        assert (fares[0].source_class == TypicalPriceSourceClass.AUTHORITATIVE) == (
            country_code in {"CH", "PL"}
        )

    # A country chosen without a city shows its reviewed city, so the comparison is never empty.
    context = build_destination_context(
        country_code="US",
        converted_amount=Decimal("100"),
        quote_currency="USD",
        as_of=date(2026, 12, 23),
    )
    assert context is not None
    assert {price.scope_label for price in context.prices} == {"New York"}


@pytest.mark.django_db
def test_payment_profiles_are_sourced_and_leave_unsupported_fields_blank():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    profiles = {
        profile.country.iso2: profile
        for profile in CulturalProfile.objects.select_related("country")
    }
    assert set(profiles) == PAYMENT_PROFILE_COUNTRIES | {"JP"}
    for profile in profiles.values():
        assert profile.is_published
        assert profile.summary
        assert profile.source_name
        assert profile.source_url.startswith("https://")
        assert profile.source_url in profile.source_notes
    # The reviewed Polish page says nothing about tipping, so the product must not either.
    assert profiles["PL"].tipping == ""


@pytest.mark.django_db
def test_payment_seed_never_overwrites_a_newer_editorial_review():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())
    newer = datetime(2027, 3, 1, tzinfo=UTC)
    CulturalProfile.objects.filter(country__iso2="FR").update(
        summary="Edited by a reviewer.", verified_at=newer
    )

    output = StringIO()
    call_command("seed_destination_context", stdout=output)

    france = CulturalProfile.objects.get(country__iso2="FR")
    assert france.summary == "Edited by a reviewer."
    assert france.verified_at == newer
    assert "Reviewed payment guidance is ready: created=0, existing=30." in output.getvalue()


@pytest.mark.django_db
def test_explore_limit_keeps_every_seeded_scope_reachable():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    destinations = build_explore_destinations(
        as_of=date(2026, 12, 22), limit=EXPLORE_DESTINATION_LIMIT
    )

    assert len(destinations) < EXPLORE_DESTINATION_LIMIT
    # Alphabetically last: the first scopes a too-low cap would drop.
    assert {"GB", "CH"} <= {destination.country_code for destination in destinations}


@pytest.mark.django_db
def test_payment_advice_leaves_an_unsupported_tipping_claim_blank():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())
    profiles = {p.country.iso2: p for p in CulturalProfile.objects.select_related("country")}

    # No official page confirms tipping here, so the guide shows no tipping card at all.
    assert {code for code, profile in profiles.items() if not profile.tipping} == {
        "PL",
        "TH",
        "ID",
        "UA",
    }
    for code, source in {"NZ": "studywithnewzealand.govt.nz", "TR": "ticaret.gov.tr"}.items():
        assert source in profiles[code].source_notes
