"""Bilateral source/destination lens uses reviewed local context, not extra FX."""

import re
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from apps.countries.models import City
from apps.culture.models import TypicalPrice, TypicalPriceCategory
from apps.exchange.tests.test_web import FakeGateway, FakeHistoricalGateway, payload
from apps.exchange.tests.test_web import reference_data as reference_data


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    # Full-page converter responses must not require a production Vite manifest in CI.
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def bilateral_prices(reference_data):
    fi, jp, eur, jpy, _fim = reference_data
    for country, currency, label, price, url in (
        (fi, eur, "Finland coffee", "5.00", "https://example.org/fi-coffee"),
        (jp, jpy, "Japan coffee", "500", "https://example.org/jp-coffee"),
    ):
        TypicalPrice.objects.create(
            country=country,
            currency=currency,
            category=TypicalPriceCategory.COFFEE,
            label=label,
            amount_low=Decimal(price),
            source_name="Reviewed local evidence",
            source_url=url,
            observed_at=timezone.localdate(),
            verified_at=timezone.now(),
            is_published=True,
        )
    return fi, jp, eur, jpy


@pytest.mark.django_db
@pytest.mark.parametrize("htmx", [False, True])
def test_bilateral_lens_preserves_independent_amounts_and_sourced_prices(
    client, bilateral_prices, htmx
):
    gateway = FakeGateway()
    headers = {"HTTP_HX_REQUEST": "true"} if htmx else {}
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        if htmx:
            response = client.post(reverse("converter"), payload(), **headers)
        else:
            response = client.get(
                reverse("converter"),
                {
                    "convert": "1",
                    **payload(),
                },
            )

    assert response.status_code == 200
    html = response.content.decode()
    assert "data-bilateral-value-lens" in html
    assert 'data-value-side="source"' in html
    assert 'data-value-side="destination"' in html
    assert "Finland coffee" in html
    assert "Japan coffee" in html
    assert "5 EUR typical" in html
    assert "500 JPY typical" in html
    assert "About 20" in html
    assert "About 34" in html
    assert "https://example.org/fi-coffee" in html
    assert "https://example.org/jp-coffee" in html
    assert len(gateway.calls) == 1


@pytest.mark.django_db
def test_bilateral_lens_is_omitted_without_published_source_prices(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    assert b"data-bilateral-value-lens" not in response.content
    assert len(gateway.calls) == 1


@pytest.mark.django_db
def test_bilateral_lens_requires_both_country_scopes(client, bilateral_prices):
    gateway = FakeGateway()
    with (
        patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway),
        patch("apps.exchange.web.converter.build_destination_context") as source_builder,
    ):
        response = client.post(
            reverse("converter"),
            payload(destination_country=""),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"data-bilateral-value-lens" not in response.content
    source_builder.assert_not_called()
    assert len(gateway.calls) == 1


@pytest.mark.django_db
def test_bilateral_lens_never_disguises_historical_fx_as_current_value(client, bilateral_prices):
    historical = FakeHistoricalGateway()
    with (
        patch("apps.exchange.views.build_historical_quote_gateway", return_value=historical),
        patch("apps.exchange.web.converter.build_destination_context") as source_builder,
    ):
        response = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="2026-09-18"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"data-bilateral-value-lens" not in response.content
    source_builder.assert_not_called()


@pytest.mark.django_db
def test_source_context_failure_never_hides_a_valid_conversion(client, bilateral_prices):
    gateway = FakeGateway()
    with (
        patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway),
        patch(
            "apps.exchange.web.converter.build_destination_context",
            side_effect=DatabaseError("optional evidence store down"),
        ),
    ):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    assert b'id="current-conversion-result"' in response.content
    assert b"data-bilateral-value-lens" not in response.content
    assert len(gateway.calls) == 1


@pytest.mark.django_db
def test_destination_city_scope_remains_explicit_in_bilateral_lens(client, bilateral_prices):
    _fi, jp, _eur, jpy = bilateral_prices
    city = City.objects.create(country=jp, slug="tokyo", name="Tokyo")
    TypicalPrice.objects.filter(country=jp).delete()
    TypicalPrice.objects.create(
        country=jp,
        city="Tokyo",
        city_ref=city,
        currency=jpy,
        category=TypicalPriceCategory.COFFEE,
        label="Tokyo coffee",
        amount_low=Decimal("600"),
        source_name="Tokyo fare source",
        source_url="https://example.org/tokyo-coffee",
        observed_at=timezone.localdate(),
        verified_at=timezone.now(),
        is_published=True,
    )
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()):
        response = client.post(
            reverse("converter"),
            payload(destination_city_slug="tokyo"),
            HTTP_HX_REQUEST="true",
        )
    assert response.status_code == 200
    html = response.content.decode()
    assert "data-bilateral-value-lens" in html
    assert "Tokyo coffee" in html
    assert "600 JPY typical · Tokyo" in html


@pytest.mark.django_db
def test_same_kind_of_purchase_shares_a_row_and_each_price_appears_once(client, bilateral_prices):
    _fi, jp, _eur, jpy = bilateral_prices
    TypicalPrice.objects.create(
        country=jp,
        currency=jpy,
        category=TypicalPriceCategory.TRANSIT,
        label="Japan ticket",
        amount_low=Decimal("200"),
        source_name="Fare source",
        source_url="https://example.org/jp-ticket",
        observed_at=timezone.localdate(),
        verified_at=timezone.now(),
        is_published=True,
    )
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    html = response.content.decode()
    section = html.split("data-conversion-place-value")[1].split("</section>")[0]
    coffee, ticket = section.split("<li>")[1:3]
    assert "5 EUR typical" in coffee and "500 JPY typical" in coffee
    assert "200 JPY typical" in ticket
    assert "No reviewed price for Finland yet." in ticket
    # What was counted and who recorded it stand once, under the counts.
    evidence = section.split("<summary>")[1]
    for name in ("Finland coffee", "Japan coffee", "Japan ticket"):
        assert section.count(name) == evidence.count(name) == 1
    assert "At a glance" not in html


@pytest.mark.django_db
def test_destination_prices_stand_alone_without_source_prices(client, bilateral_prices):
    fi, _jp, _eur, _jpy = bilateral_prices
    TypicalPrice.objects.filter(country=fi).delete()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    html = response.content.decode()
    assert "What does this money mean there?" in html
    assert "Japan coffee" in html
    assert "data-bilateral-value-lens" not in html
    assert 'data-value-side="source"' not in html


@pytest.mark.django_db
def test_planning_tools_start_collapsed_but_stay_in_the_page(client, bilateral_prices):
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    html = response.content.decode()
    assert '<details class="qa-planning-tool" open' not in html
    for region in ("payment-estimate-region", "budget-interpretation-region"):
        assert f'id="{region}"' in html


@pytest.mark.django_db
def test_a_result_says_its_sum_once_and_every_line_says_something(client, bilateral_prices):
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    html = response.content.decode()
    result = html.split('id="conversion-result-region"')[1]
    assert result.count('class="qa-note-plate"') == 1
    assert result.count('class="qa-result__output"') == 1
    # The answers stand before the lines that open.
    plate = result.index("current-conversion-result")
    assert plate < result.index("data-conversion-place-value") < result.index("data-result-more")

    more = result.split("data-result-more>")[1].split("data-local-conversion-snapshot")[0]
    lines = re.findall(
        r"<details class=\"qa-planning-tool\"[^>]*>\s*<summary>(.*?)</summary>", more, re.S
    )
    assert len(lines) >= 3
    for line in lines:
        heading, fact = re.search(
            r"<h3[^>]*>(.*?)</h3>\s*<span[^>]*>(.*?)</span>", line, re.S
        ).groups()
        assert heading.strip() and fact.strip(), line
