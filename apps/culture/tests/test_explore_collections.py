from __future__ import annotations

from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.countries.models import CountryCurrency
from apps.culture.explore_collections import (
    ExploreCollectionKind,
    build_explore_collections,
)
from apps.culture.models import CulturalProfile, StoryMoment

AS_OF = date(2026, 10, 1)


@pytest.fixture
def seeded_collections(db):
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_story_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())


@pytest.mark.django_db
def test_explore_collections_compose_all_reviewed_domain_kinds(seeded_collections):
    collections = build_explore_collections(as_of=AS_OF)

    assert [collection.kind for collection in collections] == [
        ExploreCollectionKind.CITY_MONEY_PROFILES,
        ExploreCollectionKind.CURRENCY_STORIES,
        ExploreCollectionKind.CASH_CARD_BEHAVIOUR,
        ExploreCollectionKind.SHARED_CURRENCY_COUNTRIES,
        ExploreCollectionKind.RECENTLY_REVIEWED_DESTINATIONS,
    ]
    assert all(collection.items for collection in collections)
    assert all(item.has_provenance for collection in collections for item in collection.items)


@pytest.mark.django_db
def test_city_money_profile_collection_uses_direct_city_evidence_only(seeded_collections):
    collection = next(
        collection
        for collection in build_explore_collections(as_of=AS_OF)
        if collection.kind == ExploreCollectionKind.CITY_MONEY_PROFILES
    )

    assert [item.title for item in collection.items] == [
        "Auckland, New Zealand",
        "Berlin, Germany",
        "Copenhagen, Denmark",
        "Helsinki, Finland",
        "Oslo, Norway",
        "Singapore, Singapore",
    ]
    assert all(item.city_slug for item in collection.items)
    assert all(item.reviewed_on == AS_OF for item in collection.items)
    assert all(item.key.startswith("city:") for item in collection.items)
    assert all(item.evidence for item in collection.items)


@pytest.mark.django_db
def test_currency_story_collection_is_published_provenance_aware_and_alphabetic(
    seeded_collections,
):
    collection = next(
        collection
        for collection in build_explore_collections(as_of=AS_OF)
        if collection.kind == ExploreCollectionKind.CURRENCY_STORIES
    )

    assert [item.title for item in collection.items] == [
        "Euro cash arrived in Finland",
        "Euro cash replaced the French franc",
        "Finland adopted the euro",
        "France adopted the euro",
        "The yen became Japan's currency unit",
    ]
    assert all(item.key.startswith("story:") for item in collection.items)
    assert all(item.reviewed_on is not None for item in collection.items)
    assert all(item.evidence[0].source_url.startswith("https://") for item in collection.items)


def _payment_items_over_time(*, item_limit: int = 12):
    """Collect what a short, daily changing collection shows over one month."""

    shown = {}
    for offset in range(30):
        for collection in build_explore_collections(
            as_of=AS_OF + timedelta(days=offset), item_limit=item_limit, destinations=()
        ):
            if collection.kind == ExploreCollectionKind.CASH_CARD_BEHAVIOUR:
                shown |= {item.key: item for item in collection.items}
    return shown


@pytest.mark.django_db
def test_cash_card_collection_uses_reviewed_current_country_context(seeded_collections):
    collection = next(
        collection
        for collection in build_explore_collections(as_of=AS_OF, item_limit=12)
        if collection.kind == ExploreCollectionKind.CASH_CARD_BEHAVIOUR
    )

    titles = [item.title for item in collection.items]
    assert len(titles) == 12
    assert titles == sorted(titles)
    japan = _payment_items_over_time()["payment:JP"]
    assert japan.key == "payment:JP"
    assert japan.title == "Japan"
    assert japan.country_codes == ("JP",)
    assert japan.currency_codes == ("JPY",)
    assert japan.evidence[0].source_url.startswith("https://")


@pytest.mark.django_db
def test_every_reviewed_country_gets_its_turn_in_a_short_collection(seeded_collections):
    shown = _payment_items_over_time(item_limit=3)

    reviewed = CulturalProfile.objects.filter(is_published=True, verified_at__isnull=False)
    with_guidance = {f"payment:{code}" for code in reviewed.values_list("country__iso2", flat=True)}
    # New Zealand has no reviewed payment profile: its absence stays visible.
    assert "payment:NZ" not in shown
    assert set(shown) <= with_guidance
    assert len(shown) >= 25


@pytest.mark.django_db
def test_shared_currency_collection_requires_multiple_current_primary_countries(
    seeded_collections,
):
    collection = next(
        collection
        for collection in build_explore_collections(as_of=AS_OF)
        if collection.kind == ExploreCollectionKind.SHARED_CURRENCY_COUNTRIES
    )

    assert len(collection.items) == 1
    euro = collection.items[0]
    assert euro.key == "shared-currency:EUR"
    assert euro.title == "Euro · EUR"
    assert euro.country_codes == ("FI", "FR", "DE", "IT", "NL", "PT", "ES")
    assert euro.currency_codes == ("EUR",)
    assert "Finland, France, Germany" in euro.summary
    assert euro.reviewed_on is None
    assert euro.has_provenance is True


@pytest.mark.django_db
def test_recent_destination_collection_orders_by_price_evidence_not_popularity(
    seeded_collections,
):
    collection = next(
        collection
        for collection in build_explore_collections(as_of=AS_OF)
        if collection.kind == ExploreCollectionKind.RECENTLY_REVIEWED_DESTINATIONS
    )

    review_dates = [item.reviewed_on for item in collection.items]
    assert review_dates == sorted(review_dates, reverse=True)
    same_day = [item.title for item in collection.items if item.reviewed_on == review_dates[0]]
    assert same_day == sorted(same_day)
    assert all("popular" not in item.summary.casefold() for item in collection.items)


@pytest.mark.django_db
def test_collection_item_limit_is_applied_independently_per_collection(seeded_collections):
    collections = build_explore_collections(as_of=AS_OF, item_limit=2)

    assert all(1 <= len(collection.items) <= 2 for collection in collections)
    story = next(
        collection
        for collection in collections
        if collection.kind == ExploreCollectionKind.CURRENCY_STORIES
    )
    assert len(story.items) == 2


@pytest.mark.django_db
def test_invalid_story_provenance_is_suppressed_without_hiding_valid_collection(
    seeded_collections,
):
    corrupted = StoryMoment.objects.get(external_id="curated:fi-euro-cash-changeover")
    StoryMoment.objects.filter(pk=corrupted.pk).update(
        source_url="https://user:secret@example.org/story"
    )

    collection = next(
        collection
        for collection in build_explore_collections(as_of=AS_OF)
        if collection.kind == ExploreCollectionKind.CURRENCY_STORIES
    )

    assert corrupted.title not in {item.title for item in collection.items}
    assert len(collection.items) == 4
    assert all(item.has_provenance for item in collection.items)


@pytest.mark.django_db
def test_shared_currency_collection_fails_closed_when_one_relationship_loses_provenance(
    seeded_collections,
):
    # Leave only two euro countries so one lost relationship drops below the shared threshold.
    CountryCurrency.objects.filter(currency__code="EUR").exclude(
        country__iso2__in=("FI", "DE")
    ).delete()
    germany_euro = CountryCurrency.objects.get(country__iso2="DE", currency__code="EUR")
    CountryCurrency.objects.filter(pk=germany_euro.pk).update(source="not-a-url")

    kinds = {collection.kind for collection in build_explore_collections(as_of=AS_OF)}

    assert ExploreCollectionKind.SHARED_CURRENCY_COUNTRIES not in kinds


@pytest.mark.django_db
def test_cash_card_collection_fails_closed_on_invalid_profile_provenance(seeded_collections):
    CulturalProfile.objects.update(source_url="https://user:secret@example.org/payment")

    kinds = {collection.kind for collection in build_explore_collections(as_of=AS_OF)}

    assert ExploreCollectionKind.CASH_CARD_BEHAVIOUR not in kinds


def test_explore_collection_item_limit_is_bounded():
    with pytest.raises(ValueError, match="between 1 and 12"):
        build_explore_collections(item_limit=13)


@pytest.mark.django_db
def test_collection_composition_reuses_prebuilt_destination_rows(seeded_collections):
    from apps.culture.explore import EXPLORE_DESTINATION_LIMIT, build_explore_destinations

    destinations = build_explore_destinations(as_of=AS_OF, limit=EXPLORE_DESTINATION_LIMIT)
    with patch(
        "apps.culture.explore_collections.build_explore_destinations",
        side_effect=AssertionError("destination composition should be reused"),
    ):
        collections = build_explore_collections(
            as_of=AS_OF,
            destinations=destinations,
        )

    assert len(collections) == 5
