from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.culture.models import (
    CulturalProfile,
    PublicHolidayObservation,
    TypicalPrice,
    TypicalPriceCategory,
    TypicalPriceConfidence,
    TypicalPriceSourceClass,
)
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, ConversionResult, RateQuote
from apps.travel.models import SavedScenarioKind, SavedScenarioSpendSource
from apps.travel.scenario_web import _before_you_go
from apps.travel.scenarios import (
    SavedScenarioSpec,
    create_saved_scenario,
    record_scenario_recheck,
    record_scenario_spend,
)

User = get_user_model()


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def offline_pack_scenario(db):
    eur = Currency.objects.create(code="EUR", name="Euro", minor_units=2)
    jpy = Currency.objects.create(code="JPY", name="Japanese yen", minor_units=0)
    fi = Country.objects.create(iso2="FI", iso3="FIN", name="Finland")
    jp = Country.objects.create(iso2="JP", iso3="JPN", name="Japan")
    CountryCurrency.objects.create(country=fi, currency=eur, is_primary=True, source="test")
    CountryCurrency.objects.create(country=jp, currency=jpy, is_primary=True, source="test")
    tokyo = City.objects.create(country=jp, slug="tokyo", name="Tokyo")
    owner = User.objects.create_user(username="offline-pack-owner", password="StrongPass-482!")

    initial = ConversionResult(
        input_amount=Decimal("600"),
        output_amount=Decimal("104700"),
        quote=RateQuote(
            base_currency="EUR",
            quote_currency="JPY",
            rate=Decimal("174.5"),
            requested_date=None,
            effective_date=date(2026, 9, 30),
            fetched_at=datetime(2026, 9, 30, 18, tzinfo=UTC),
            provider_policy=DEFAULT_SOURCE_POLICY,
            provider_keys=("ecb",),
            historical=False,
        ),
        stale=False,
    )
    scenario = create_saved_scenario(
        owner,
        spec=SavedScenarioSpec(
            kind=SavedScenarioKind.BUDGET,
            title="Tokyo five days",
            source_currency=eur,
            destination_currency=jpy,
            source_country=fi,
            destination_country=jp,
            destination_city=tokyo,
            source_amount=Decimal("600"),
            duration_days=5,
            travelers=1,
        ),
        conversion=initial,
    )

    record_scenario_spend(
        scenario,
        amount=Decimal("4700"),
        source=SavedScenarioSpendSource.CAMERA,
    )
    record_scenario_recheck(
        scenario,
        conversion=ConversionResult(
            input_amount=Decimal("600"),
            output_amount=Decimal("120000"),
            quote=RateQuote(
                base_currency="EUR",
                quote_currency="JPY",
                rate=Decimal("200"),
                requested_date=None,
                effective_date=date(2026, 10, 1),
                fetched_at=datetime(2026, 10, 1, 7, tzinfo=UTC),
                provider_policy=DEFAULT_SOURCE_POLICY,
                provider_keys=("ecb",),
                historical=False,
            ),
            stale=False,
        ),
    )

    CulturalProfile.objects.create(
        country=jp,
        summary="Cards are widely accepted in many urban situations, while some cash use remains.",
        payment_customs="Check the merchant total before confirming payment.",
        cash_usage="Carry a modest cash fallback for smaller cash-preferred situations.",
        tipping="Tipping is generally not expected in ordinary service settings.",
        atm_notes="Use clearly identified ATMs and review issuer fees separately.",
        dcc_warning="If offered a home-currency conversion, compare it with the local-currency option.",
        source_name="Japan travel payment source",
        source_url="https://example.com/japan-payment",
        verified_at=timezone.now(),
        is_published=True,
    )
    TypicalPrice.objects.create(
        country=jp,
        city_ref=tokyo,
        category=TypicalPriceCategory.COFFEE,
        label="Coffee",
        amount_low=Decimal("450"),
        amount_high=Decimal("650"),
        currency=jpy,
        source_name="Tokyo price source",
        source_url="https://example.com/tokyo-coffee",
        observed_at=timezone.localdate(),
        verified_at=timezone.now(),
        source_class=TypicalPriceSourceClass.CURATED_FACTUAL,
        confidence=TypicalPriceConfidence.MEDIUM,
        is_published=True,
    )

    return owner, scenario


def _pack_text(client, scenario) -> str:
    response = client.get(reverse("download_offline_destination_pack", args=(scenario.pk,)))
    return " ".join(response.content.decode().split())


@pytest.mark.django_db
def test_owner_downloads_self_contained_offline_pack_with_saved_freshness_semantics(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    client.force_login(owner)

    response = client.get(
        reverse("download_offline_destination_pack", args=(scenario.pk,)),
    )

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    assert "attachment;" in response["Content-Disposition"]
    assert "tokyo-japan" in response["Content-Disposition"]
    cache_control = response["Cache-Control"]
    assert "private" in cache_control
    assert "no-store" in cache_control
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert response["Referrer-Policy"] == "no-referrer"

    text = " ".join(response.content.decode("utf-8").split())
    assert "Offline means stored, not live." in text
    assert "600 EUR → 120 000 JPY" in text
    assert "Rate 200" in text
    assert "Effective 1 Oct 2026" in text
    assert "source ecb" in text
    # Remaining budget deliberately stays anchored to the immutable initial output.
    assert "100 000 JPY left" in text
    assert "Budget 104 700 JPY" in text
    assert "spent 4700 JPY" in text
    assert "Coffee" in text
    assert "450–650 JPY" in text
    assert "Tokyo price source" in text
    assert "How to pay" in text
    assert "Japan travel payment source" in text
    assert "It has no receipts, shops or card numbers." in text

    html = response.content.decode("utf-8").lower()
    assert "<script" not in html
    assert 'rel="stylesheet"' not in html
    assert 'data-offline-pack-version="1"' in html


@pytest.mark.django_db
def test_the_pack_teaches_a_rule_for_reading_prices_without_the_phone(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    client.force_login(owner)

    text = _pack_text(client, scenario)

    # The last saved rate is 200 yen to the euro.
    assert "Without the phone" in text
    assert "Drop two zeros, then halve it" in text


@pytest.mark.django_db
def test_the_pack_leaves_the_rule_out_when_there_are_no_reviewed_prices(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    TypicalPrice.objects.all().delete()
    client.force_login(owner)

    assert "Without the phone" not in _pack_text(client, scenario)


@pytest.mark.django_db
def test_a_saved_trip_offers_ways_to_get_a_feel_for_the_place(client, offline_pack_scenario):
    owner, scenario = offline_pack_scenario
    client.force_login(owner)

    response = client.get(reverse("saved_scenario_detail", args=(scenario.pk,)))
    links = response.context["before_you_go"]

    assert links["place"] == "Tokyo"
    for name in ("usual_day_url", "feel_url"):
        assert "home=FI" in links[name]
        assert "there=JP%3Atokyo" in links[name]
    # The trip in another year starts from the amount that was saved, not from the last recheck.
    assert "amount=600&" in links["year_trip"]["href"]


@pytest.mark.django_db
def test_offline_pack_destination_context_failure_degrades_without_losing_saved_money(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    client.force_login(owner)

    with patch(
        "apps.travel.offline_pack.build_destination_context_default",
        side_effect=DatabaseError("context unavailable"),
    ):
        response = client.get(
            reverse("download_offline_destination_pack", args=(scenario.pk,)),
        )

    assert response.status_code == 200
    text = " ".join(response.content.decode("utf-8").split())
    assert "600 EUR → 120 000 JPY" in text
    assert "100 000 JPY left" in text
    assert "Context was unavailable when this pack was generated" in text
    assert "We did not guess the missing prices or advice." in text


@pytest.mark.django_db
def test_offline_pack_download_is_owner_scoped_and_requires_login(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    other = User.objects.create_user(username="offline-pack-other", password="StrongPass-482!")

    anonymous = client.get(
        reverse("download_offline_destination_pack", args=(scenario.pk,)),
    )
    assert anonymous.status_code == 302
    assert reverse("login") in anonymous.url

    client.force_login(other)
    forbidden = client.get(
        reverse("download_offline_destination_pack", args=(scenario.pk,)),
    )
    assert forbidden.status_code == 404
    # The error is an ordinary page of the site, so it may load the site's styles.
    assert "style-src 'self'" in forbidden["Content-Security-Policy"]

    client.force_login(owner)
    allowed = client.get(
        reverse("download_offline_destination_pack", args=(scenario.pk,)),
    )
    assert allowed.status_code == 200
    assert "style-src 'self'" not in allowed["Content-Security-Policy"]


@pytest.mark.django_db
def test_saved_budget_detail_exposes_offline_pack_action_and_explicit_app_snapshot_control(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    client.force_login(owner)

    response = client.get(reverse("saved_scenario_detail", args=(scenario.pk,)))

    assert response.status_code == 200
    assert b"Take it offline" in response.content
    assert b"Download file" in response.content
    download_url = reverse("download_offline_destination_pack", args=(scenario.pk,)).encode()
    assert response.content.count(download_url) == 1
    assert b"Save trip for offline" in response.content
    assert b"Nothing is stored on this" in response.content
    assert reverse("offline_trip_snapshot", args=(scenario.pk,)).encode() in response.content
    assert b'data-offline-trip-revision="' in response.content


@pytest.mark.django_db
def test_explicit_offline_app_snapshot_is_private_owner_scoped_and_versioned(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    snapshot_url = reverse("offline_trip_snapshot", args=(scenario.pk,))

    anonymous = client.get(snapshot_url)
    assert anonymous.status_code == 302
    assert reverse("login") in anonymous.url

    other = User.objects.create_user(
        username="offline-snapshot-other",
        password="StrongPass-482!",
    )
    client.force_login(other)
    assert client.get(snapshot_url).status_code == 404

    client.force_login(owner)
    response = client.get(snapshot_url)

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    cache_control = response["Cache-Control"]
    assert "private" in cache_control
    assert "no-store" in cache_control
    assert response["Pragma"] == "no-cache"
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert response["Referrer-Policy"] == "no-referrer"
    assert response["X-Cultural-Currency-Offline-Snapshot"] == "1"
    policy = response["Content-Security-Policy"]
    assert "default-src 'none'" in policy
    assert "script-src 'none'" in policy
    assert "style-src 'unsafe-inline'" in policy
    revision = response["X-Cultural-Currency-Snapshot-Revision"]
    assert len(revision) == 24
    assert response["X-Cultural-Currency-Snapshot-Generated-At"]

    html = response.content.decode("utf-8")
    assert f'data-offline-snapshot-revision="{revision}"' in html
    assert "Offline means stored, not live." in html
    assert "<script" not in html.lower()
    assert 'rel="stylesheet"' not in html.lower()
    assert "attachment;" not in response.headers.get("Content-Disposition", "")


@pytest.mark.django_db
def test_offline_snapshot_revision_changes_when_confirmed_spend_changes(
    client,
    offline_pack_scenario,
):
    owner, scenario = offline_pack_scenario
    client.force_login(owner)
    snapshot_url = reverse("offline_trip_snapshot", args=(scenario.pk,))

    before = client.get(snapshot_url)
    before_revision = before["X-Cultural-Currency-Snapshot-Revision"]

    record_scenario_spend(
        scenario,
        amount=Decimal("300"),
        source=SavedScenarioSpendSource.MANUAL,
    )

    after = client.get(snapshot_url)
    after_revision = after["X-Cultural-Currency-Snapshot-Revision"]

    assert before_revision != after_revision
    normalized = " ".join(after.content.decode("utf-8").split())
    assert "spent 5000 JPY" in normalized


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("kind", "offered"), [(SavedScenarioKind.TRIP, True), (SavedScenarioKind.SHOPPING, False)]
)
def test_every_saved_trip_gets_its_ways_in_and_a_purchase_does_not(
    offline_pack_scenario, kind, offered
):
    _owner, scenario = offline_pack_scenario
    scenario.kind = kind

    links = _before_you_go(scenario, scenario.observations.first(), as_of=timezone.localdate())

    assert (links is not None) is offered


@pytest.mark.django_db
def test_offline_copy_names_the_holidays_of_the_stay(client, offline_pack_scenario):
    owner, scenario = offline_pack_scenario
    scenario.travel_start_date = date(2027, 1, 9)
    scenario.travel_end_date = date(2027, 1, 13)
    scenario.save()
    PublicHolidayObservation.objects.create(
        country=scenario.destination_country,
        date=date(2027, 1, 11),
        name="Coming of Age Day",
        source_name="Holiday source",
        source_url="https://example.test/holidays",
        source_retrieved_at=datetime(2026, 12, 23, tzinfo=UTC),
    )
    client.force_login(owner)

    with patch("apps.travel.offline_pack.timezone.localdate", return_value=date(2026, 12, 23)):
        page = client.get(reverse("download_offline_destination_pack", args=(scenario.pk,)))
    with patch("apps.travel.offline_pack.build_trip_holidays", side_effect=DatabaseError):
        without = client.get(reverse("download_offline_destination_pack", args=(scenario.pk,)))

    assert page.status_code == without.status_code == 200
    assert b"Coming of Age Day" in page.content
    assert b"Monday, 11 January 2027" in page.content
    assert b"may be closed or keep shorter hours" in page.content
    assert b"Holidays while you are there" not in without.content
