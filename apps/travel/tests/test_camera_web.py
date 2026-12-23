from __future__ import annotations

import io
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.culture.models import TypicalPrice
from apps.exchange.ai_quota import AIQuotaSurface
from apps.exchange.camera import (
    CameraAmountCandidate,
    CameraCandidateKind,
    CameraConfidence,
    CameraExtraction,
    load_confirmed_camera_amount_token,
    make_camera_candidate_token,
    make_confirmed_camera_amount_token,
)
from apps.exchange.camera_service import (
    CameraFeatureDisabled,
    CameraProviderUnavailable,
    CameraScanDelivery,
)
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, ConversionResult, RateQuote
from apps.travel.camera_scope import camera_scope_for_scenario
from apps.travel.models import SavedScenarioKind, SavedScenarioSpendSource
from apps.travel.scenarios import SavedScenarioSpec, create_saved_scenario

User = get_user_model()


def _png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (500, 300), "white").save(output, format="PNG")
    return output.getvalue()


def _normalized_response_text(response) -> str:
    return " ".join(response.content.decode("utf-8").split())


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def camera_scenario(db):
    eur = Currency.objects.create(code="EUR", name="Euro", minor_units=2)
    jpy = Currency.objects.create(code="JPY", name="Japanese yen", minor_units=0)
    fi = Country.objects.create(iso2="FI", iso3="FIN", name="Finland")
    jp = Country.objects.create(iso2="JP", iso3="JPN", name="Japan")
    CountryCurrency.objects.create(country=fi, currency=eur, is_primary=True, source="test")
    CountryCurrency.objects.create(country=jp, currency=jpy, is_primary=True, source="test")
    tokyo = City.objects.create(country=jp, slug="tokyo", name="Tokyo")
    owner = User.objects.create_user(username="camera-owner", password="StrongPass-482!")

    conversion = ConversionResult(
        input_amount=Decimal("600"),
        output_amount=Decimal("104700"),
        quote=RateQuote(
            base_currency="EUR",
            quote_currency="JPY",
            rate=Decimal("174.5"),
            requested_date=None,
            effective_date=date(2026, 10, 1),
            fetched_at=datetime(2026, 10, 1, 4, tzinfo=UTC),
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
            title="Tokyo budget",
            source_currency=eur,
            destination_currency=jpy,
            source_country=fi,
            destination_country=jp,
            destination_city=tokyo,
            source_amount=Decimal("600"),
            duration_days=5,
        ),
        conversion=conversion,
    )
    return owner, scenario


def _delivery(*candidates: CameraAmountCandidate) -> CameraScanDelivery:
    return CameraScanDelivery(
        extraction=CameraExtraction(
            candidates=tuple(candidates),
            provider_model="fake-camera",
            provider_response_id="response-1",
        ),
        image_width=1200,
        image_height=800,
    )


def _candidate(
    amount: str,
    *,
    currency: str = "JPY",
    confidence: CameraConfidence = CameraConfidence.HIGH,
) -> CameraAmountCandidate:
    return CameraAmountCandidate(
        amount=Decimal(amount),
        currency_code=currency,
        kind=CameraCandidateKind.TOTAL,
        confidence=confidence,
    )


@pytest.mark.django_db
def test_saved_budget_exposes_camera_action_only_when_runtime_capability_is_enabled(
    client,
    camera_scenario,
    settings,
):
    owner, scenario = camera_scenario
    client.force_login(owner)

    settings.AI_CAMERA_EXTRACTION_ENABLED = False
    disabled = client.get(reverse("saved_scenario_detail", args=(scenario.pk,)))
    assert disabled.status_code == 200
    assert b"Scan a price" not in disabled.content

    settings.AI_CAMERA_EXTRACTION_ENABLED = True
    enabled = client.get(reverse("saved_scenario_detail", args=(scenario.pk,)))
    assert enabled.status_code == 200
    assert b"Scan a price" in enabled.content
    assert reverse("camera_scan_saved_scenario", args=(scenario.pk,)).encode() in enabled.content


@pytest.mark.django_db
def test_camera_page_is_owner_scoped_and_explains_ephemeral_privacy(client, camera_scenario):
    owner, scenario = camera_scenario
    client.force_login(owner)

    response = client.get(reverse("camera_scan_saved_scenario", args=(scenario.pk,)))

    assert response.status_code == 200
    assert b"Scan a price" in response.content
    assert b"We do not keep the photo." in response.content
    assert b"Nothing is counted until you say the amount is right." in response.content
    assert b'name="robots" content="noindex"' in response.content
    assert scenario.spend_entries.count() == 0


@pytest.mark.django_db
def test_camera_page_requires_owner_login(client, camera_scenario):
    _, scenario = camera_scenario
    other = User.objects.create_user(username="camera-other", password="StrongPass-482!")

    anonymous = client.get(reverse("camera_scan_saved_scenario", args=(scenario.pk,)))
    assert anonymous.status_code == 302
    assert reverse("login") in anonymous.url

    client.force_login(other)
    forbidden = client.get(reverse("camera_scan_saved_scenario", args=(scenario.pk,)))
    assert forbidden.status_code == 404


@pytest.mark.django_db
def test_scan_shows_only_confirmation_paths_compatible_with_trip_currency(
    client,
    camera_scenario,
):
    owner, scenario = camera_scenario
    client.force_login(owner)
    service = Mock()
    service.scan.return_value = _delivery(
        _candidate("4800"),
        _candidate("52.40", currency="USD", confidence=CameraConfidence.MEDIUM),
        _candidate("820", currency=""),
    )

    with patch(
        "apps.travel.camera_web.build_camera_extraction_service",
        return_value=service,
    ):
        response = client.post(
            reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
            {
                "action": "scan",
                "image": SimpleUploadedFile(
                    "receipt.png",
                    _png_bytes(),
                    content_type="image/png",
                ),
            },
        )

    assert response.status_code == 200
    # What can be confirmed stands in a field to correct; the dollars are only named.
    assert b'value="4800"' in response.content
    assert b"52.4 USD" in response.content
    assert b'value="820"' in response.content
    assert response.content.count(b"This is right") == 2
    text = _normalized_response_text(response)
    assert "is not in JPY, the money of this trip, so it cannot be added here." in text
    assert b"receipt.png" not in response.content
    assert scenario.spend_entries.count() == 0
    service.scan.assert_called_once()
    assert service.scan.call_args.kwargs["expected_currency"] == "JPY"


@pytest.mark.django_db
def test_invalid_camera_upload_never_calls_provider(client, camera_scenario):
    owner, scenario = camera_scenario
    client.force_login(owner)
    service = Mock()

    with patch(
        "apps.travel.camera_web.build_camera_extraction_service",
        return_value=service,
    ):
        response = client.post(
            reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
            {
                "action": "scan",
                "image": SimpleUploadedFile(
                    "payload.gif",
                    b"GIF89a",
                    content_type="image/gif",
                ),
            },
        )

    assert response.status_code == 422
    assert b"Use a JPEG, PNG or WebP image." in response.content
    service.scan.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "failure",
    [
        CameraFeatureDisabled("disabled"),
        CameraProviderUnavailable("unavailable"),
    ],
)
def test_camera_provider_failure_is_non_persisting_and_recoverable(
    client,
    camera_scenario,
    failure,
):
    owner, scenario = camera_scenario
    client.force_login(owner)
    service = Mock()
    service.scan.side_effect = failure

    with patch(
        "apps.travel.camera_web.build_camera_extraction_service",
        return_value=service,
    ):
        response = client.post(
            reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
            {
                "action": "scan",
                "image": SimpleUploadedFile(
                    "price.png",
                    _png_bytes(),
                    content_type="image/png",
                ),
            },
        )

    assert response.status_code == 503
    assert b"Photos cannot be read right now" in response.content
    assert b"Nothing was saved." in response.content
    assert scenario.spend_entries.count() == 0


@pytest.mark.django_db
def test_user_can_correct_and_confirm_candidate_without_persisting_spend(
    client,
    camera_scenario,
):
    owner, scenario = camera_scenario
    client.force_login(owner)
    candidate = _candidate("4800")
    scope = camera_scope_for_scenario(scenario.pk)
    token = make_camera_candidate_token(candidate, scope=scope)

    response = client.post(
        reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
        {
            "action": "confirm",
            "candidate_token": token,
            "amount": "4750",
        },
    )

    assert response.status_code == 200
    assert b"4750 JPY" in response.content
    text = _normalized_response_text(response)
    assert "We did not keep your photo." in text
    assert "Not counted yet." in text
    assert "Add to my spending" in text
    # This trip's city holds no checked price here, so no comparison is offered.
    assert "Is it a usual price" not in text
    assert reverse("add_confirmed_camera_spend", args=(scenario.pk,)).encode() in response.content
    assert scenario.spend_entries.count() == 0

    match = re.search(
        rb'name="confirmed_camera_token"\s+value="([^"]+)"',
        response.content,
    )
    assert match is not None
    confirmed = load_confirmed_camera_amount_token(
        match.group(1).decode("utf-8"),
        expected_scope=scope,
    )
    assert confirmed.amount == Decimal("4750")
    assert confirmed.currency_code == "JPY"


@pytest.mark.django_db
def test_explicit_currency_mismatch_cannot_cross_confirmation_boundary(
    client,
    camera_scenario,
):
    owner, scenario = camera_scenario
    client.force_login(owner)
    scope = camera_scope_for_scenario(scenario.pk)
    token = make_camera_candidate_token(
        _candidate("52.40", currency="USD"),
        scope=scope,
    )

    response = client.post(
        reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
        {
            "action": "confirm",
            "candidate_token": token,
            "amount": "52",
        },
    )

    assert response.status_code == 422
    assert b"appears to use USD" in response.content
    assert b"saved trip uses JPY" in response.content
    assert scenario.spend_entries.count() == 0


@pytest.mark.django_db
def test_tampered_camera_candidate_cannot_be_confirmed(client, camera_scenario):
    owner, scenario = camera_scenario
    client.force_login(owner)
    scope = camera_scope_for_scenario(scenario.pk)
    token = make_camera_candidate_token(_candidate("4800"), scope=scope)

    response = client.post(
        reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
        {
            "action": "confirm",
            "candidate_token": token + "tampered",
            "amount": "4800",
        },
    )

    assert response.status_code == 422
    assert b"Camera candidate token is invalid." in response.content
    assert scenario.spend_entries.count() == 0


@pytest.mark.django_db
def test_confirmed_camera_amount_can_be_explicitly_added_to_trip_budget(
    client,
    camera_scenario,
):
    owner, scenario = camera_scenario
    client.force_login(owner)
    scope = camera_scope_for_scenario(scenario.pk)
    token = make_confirmed_camera_amount_token(
        scope=scope,
        amount=Decimal("4750"),
        currency_code="JPY",
    )

    response = client.post(
        reverse("add_confirmed_camera_spend", args=(scenario.pk,)),
        {
            "confirmed_camera_token": token,
            # An editable amount field is intentionally ignored by this endpoint.
            "amount": "1",
        },
    )

    assert response.status_code == 302
    assert response.url == reverse("saved_scenario_detail", args=(scenario.pk,))
    entry = scenario.spend_entries.get()
    assert entry.amount == Decimal("4750.000000000000")
    assert entry.source == SavedScenarioSpendSource.CAMERA

    detail = client.get(response.url)
    text = _normalized_response_text(detail)
    assert "99 950 JPY" in text
    assert "From a photo" in text


@pytest.mark.django_db
def test_replaying_same_confirmed_camera_token_is_idempotent(
    client,
    camera_scenario,
):
    owner, scenario = camera_scenario
    client.force_login(owner)
    token = make_confirmed_camera_amount_token(
        scope=camera_scope_for_scenario(scenario.pk),
        amount=Decimal("4750"),
        currency_code="JPY",
    )
    payload = {"confirmed_camera_token": token}

    first = client.post(
        reverse("add_confirmed_camera_spend", args=(scenario.pk,)),
        payload,
    )
    replay = client.post(
        reverse("add_confirmed_camera_spend", args=(scenario.pk,)),
        payload,
    )

    assert first.status_code == 302
    assert replay.status_code == 302
    assert scenario.spend_entries.count() == 1
    assert scenario.spend_entries.get().amount == Decimal("4750.000000000000")


@pytest.mark.django_db
def test_separate_camera_confirmations_of_same_amount_remain_distinct(
    client,
    camera_scenario,
):
    owner, scenario = camera_scenario
    client.force_login(owner)
    scope = camera_scope_for_scenario(scenario.pk)
    first_token = make_confirmed_camera_amount_token(
        scope=scope,
        amount=Decimal("4750"),
        currency_code="JPY",
    )
    second_token = make_confirmed_camera_amount_token(
        scope=scope,
        amount=Decimal("4750"),
        currency_code="JPY",
    )

    assert first_token != second_token

    for token in (first_token, second_token):
        response = client.post(
            reverse("add_confirmed_camera_spend", args=(scenario.pk,)),
            {"confirmed_camera_token": token},
        )
        assert response.status_code == 302

    assert scenario.spend_entries.count() == 2
    assert list(scenario.spend_entries.values_list("amount", flat=True)) == [
        Decimal("4750.000000000000"),
        Decimal("4750.000000000000"),
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "token_factory",
    [
        lambda scenario: make_confirmed_camera_amount_token(
            scope="saved-scenario:999999",
            amount=Decimal("4750"),
            currency_code="JPY",
        ),
        lambda scenario: make_confirmed_camera_amount_token(
            scope=camera_scope_for_scenario(scenario.pk),
            amount=Decimal("52"),
            currency_code="USD",
        ),
        lambda scenario: (
            make_confirmed_camera_amount_token(
                scope=camera_scope_for_scenario(scenario.pk),
                amount=Decimal("4750"),
                currency_code="JPY",
            )
            + "tampered"
        ),
    ],
)
def test_invalid_camera_spend_handoff_never_persists(
    client,
    camera_scenario,
    token_factory,
):
    owner, scenario = camera_scenario
    client.force_login(owner)

    response = client.post(
        reverse("add_confirmed_camera_spend", args=(scenario.pk,)),
        {"confirmed_camera_token": token_factory(scenario)},
        follow=True,
    )

    assert response.status_code == 200
    assert scenario.spend_entries.count() == 0
    assert b"could not be added" in response.content
    assert response.redirect_chain[-1][0] == reverse(
        "camera_scan_saved_scenario",
        args=(scenario.pk,),
    )


@pytest.mark.django_db
def test_camera_spend_handoff_is_owner_scoped(client, camera_scenario):
    _owner, scenario = camera_scenario
    other = User.objects.create_user(username="camera-spend-other", password="StrongPass-482!")
    client.force_login(other)
    token = make_confirmed_camera_amount_token(
        scope=camera_scope_for_scenario(scenario.pk),
        amount=Decimal("4750"),
        currency_code="JPY",
    )

    response = client.post(
        reverse("add_confirmed_camera_spend", args=(scenario.pk,)),
        {"confirmed_camera_token": token},
    )

    assert response.status_code == 404
    assert scenario.spend_entries.count() == 0


@pytest.mark.django_db
def test_camera_spend_handoff_requires_login(client, camera_scenario):
    _owner, scenario = camera_scenario
    token = make_confirmed_camera_amount_token(
        scope=camera_scope_for_scenario(scenario.pk),
        amount=Decimal("4750"),
        currency_code="JPY",
    )

    response = client.post(
        reverse("add_confirmed_camera_spend", args=(scenario.pk,)),
        {"confirmed_camera_token": token},
    )

    assert response.status_code == 302
    assert reverse("login") in response.url
    assert scenario.spend_entries.count() == 0


@pytest.mark.django_db
def test_spent_camera_quota_never_sends_the_image_to_the_provider(client, camera_scenario):
    owner, scenario = camera_scenario
    client.force_login(owner)

    with (
        patch.dict("apps.exchange.ai_quota._LIMITS", {AIQuotaSurface.CAMERA: 0}),
        patch("apps.travel.camera_web.build_camera_extraction_service") as service_factory,
    ):
        response = client.post(
            reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
            {
                "action": "scan",
                "image": SimpleUploadedFile("menu.png", _png_bytes(), content_type="image/png"),
            },
        )

    assert response.status_code == 429
    assert "Retry-After" in response
    assert "add the amount to the trip by hand" in _normalized_response_text(response)
    service_factory.assert_not_called()


@pytest.mark.django_db
def test_a_confirmed_amount_can_be_put_beside_checked_prices(client, camera_scenario):
    owner, scenario = camera_scenario
    client.force_login(owner)
    TypicalPrice.objects.create(
        country=scenario.destination_country,
        city_ref=scenario.destination_city,
        city="Tokyo",
        currency=scenario.destination_currency,
        category="casual_meal",
        unit="meal",
        label="Meal",
        amount_low=900,
        amount_high=1500,
        source_name="Example",
        source_url="https://example.com/prices",
        observed_at=timezone.localdate(),
        verified_at=timezone.now(),
        is_published=True,
    )
    token = make_camera_candidate_token(
        _candidate("4800"), scope=camera_scope_for_scenario(scenario.pk)
    )
    response = client.post(
        reverse("camera_scan_saved_scenario", args=(scenario.pk,)),
        {"action": "confirm", "candidate_token": token, "amount": "4750"},
    )

    assert "Is it a usual price in Tokyo?" in _normalized_response_text(response)
    # Only what has a checked price here is offered, and looking adds nothing to the trip.
    (meal,) = response.context["usual_price"]["choices"]
    assert meal["name"] == "Meal"
    assert "amount=4750" in meal["url"] and "home=EUR" in meal["url"]
    assert scenario.spend_entries.count() == 0
