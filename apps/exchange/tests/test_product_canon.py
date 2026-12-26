from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.exchange.tests.test_web import FakeGateway, payload
from apps.exchange.tests.test_web import reference_data as reference_data


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.mark.django_db
def test_current_conversion_surfaces_canon_decision_layer_and_cultural_portal(
    client,
    reference_data,
):
    gateway = FakeGateway()

    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    body = response.content.decode()

    assert "qa-home-hero" not in body  # HTMX returns only the converter panel.
    # Nothing reviewed exists for this destination, so the page does not claim a meaning.
    assert "What does this money mean there?" not in body
    assert "We have no reviewed everyday prices or payment advice for Japan yet." in body
    assert 'data-decision-kind="payment"' in body
    assert "Keep this trip, not just the currency pair." in body
    assert "Save trip on this device" in body
    assert "sign in and save it there" in body
    assert "data-trip-save-entry" in body
    # No story of the yen is published here, so the panel does not pretend to have one.
    assert "The money behind the number" in body
    assert body.count("qa-country-preview") >= 2
    assert body.count("data-culture-open=") == 2
    # The answer sits on the plate of the destination, engraved with its currency.
    assert '<div class="qa-note-plate" data-country-theme="jp">' in " ".join(body.split())
    # Its rosette is drawn twice and no more: on the answer, and as the mark of the plate above.
    assert body.count('data-engraving="JPY"') == 2
    assert body.count('data-engraving="EUR"') == 1
    assert len(gateway.calls) == 1


@pytest.mark.django_db
def test_a_trip_is_named_after_the_chosen_city(client):
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)
    chosen = payload() | {"destination_city_slug": "tokyo"}

    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()):
        body = client.post(reverse("converter"), chosen, HTTP_HX_REQUEST="true").content.decode()

    assert 'placeholder="Tokyo trip"' in body
    assert "Save this amount and rate for Tokyo," in " ".join(body.split())


@pytest.mark.django_db
def test_full_converter_page_uses_market_promise_and_progressive_paths(client, reference_data):
    response = client.get(reverse("converter"))

    assert response.status_code == 200
    body = response.content.decode()
    assert "Your money, <em>there</em> and <em>then</em>." in body
    # The first screen shows the past too: a country, a year and a street of that time.
    assert 'class="qa-then-card"' in body
    assert "images/period-photos/" in body
    # The converter comes before the postcard, so on a phone nothing stands above the sum.
    assert body.index('id="converter-panel"') < body.index('class="qa-then-card"')
    # One set of links to the other tools, not two saying the same thing.
    assert body.count('data-money-studio-action="destination"') == 1
    assert body.count('data-money-studio-action="shopping"') == 1
    assert "More ways to use Cultural Currency Converter" not in body
