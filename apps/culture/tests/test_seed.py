from __future__ import annotations

from datetime import UTC, date, datetime
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.culture.currency_story_seed import load_currency_stories
from apps.culture.explore import EXPLORE_DESTINATION_LIMIT, build_explore_destinations
from apps.culture.models import (
    CulturalProfile,
    StoryMoment,
    StoryMomentStatus,
    TypicalPrice,
    TypicalPriceCategory,
)
from apps.culture.payment_seed import PAYMENT_PROFILE_COUNTRIES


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
