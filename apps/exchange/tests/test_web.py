import re
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.db import DatabaseError, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.exchange.cache import HistoricalSeriesGateway
from apps.exchange.domain import (
    DEFAULT_SOURCE_POLICY,
    HistoricalObservationUnavailable,
    ObservationGranularity,
    RateQuote,
    RateSeries,
    RateSeriesGrouping,
    RateSeriesPoint,
)
from apps.exchange.money_context import MoneyContext, MoneyContextState
from apps.exchange.providers.base import FxProviderUnavailable
from apps.exchange.providers.deterministic_test import DeterministicTestFxProvider
from apps.media.models import (
    DatePrecision,
    MediaAsset,
    MediaKind,
    MediaRole,
    MediaSourceKind,
    MediaStatus,
)


class FakeGateway:
    def __init__(self, *, stale=False):
        self.stale = stale
        self.calls = []

    def stored(self, base, quote, policy, *, now):
        """Nothing is kept yet, so the page shows no figure until the newest rate comes."""

        return None

    def get(self, base, quote, policy, *, now):
        self.calls.append((base, quote, policy))
        return (
            RateQuote(
                base_currency=base,
                quote_currency=quote,
                rate=Decimal("174.50") if (base, quote) == ("EUR", "JPY") else Decimal("0.0057"),
                requested_date=None,
                effective_date=date(2026, 9, 18),
                fetched_at=datetime(2026, 9, 20, 8, tzinfo=UTC),
                provider_policy=DEFAULT_SOURCE_POLICY,
                provider_keys=("ecb",),
                historical=False,
            ),
            self.stale,
        )


class UnavailableGateway:
    def stored(self, base, quote, policy, *, now):
        return None

    def get(self, *args, **kwargs):
        raise FxProviderUnavailable("down")


class UnrepresentableGateway:
    def stored(self, base, quote, policy, *, now):
        return None

    def get(self, base, quote, policy, *, now):
        return (
            RateQuote(
                base_currency=base,
                quote_currency=quote,
                rate=Decimal("1E+50"),
                requested_date=None,
                effective_date=date(2026, 9, 18),
                fetched_at=datetime(2026, 9, 20, 8, tzinfo=UTC),
                provider_policy=policy,
                provider_keys=("ecb",),
                historical=False,
            ),
            False,
        )


class FakeSeriesGateway:
    def __init__(self, *, stale=False):
        self.stale = stale
        self.calls = []

    def get(self, base, quote, start_date, end_date, grouping, policy, *, now):
        self.calls.append((base, quote, start_date, end_date, grouping, policy, now))
        midpoint = start_date + (end_date - start_date) // 2
        points = (
            RateSeriesPoint(start_date, Decimal("170.25"), ("ecb",)),
            RateSeriesPoint(midpoint, Decimal("178.40"), ("ecb",)),
            RateSeriesPoint(end_date, Decimal("174.50"), ("ecb",)),
        )
        return (
            RateSeries(
                base_currency=base,
                quote_currency=quote,
                start_date=start_date,
                end_date=end_date,
                grouping=grouping,
                points=points,
                fetched_at=datetime(2026, 9, 20, 8, tzinfo=UTC),
                provider_policy=policy,
                observation_granularity=ObservationGranularity.DAILY,
            ),
            self.stale,
        )


class FakeHistoricalGateway:
    def __init__(self, *, effective_date=None, granularity=ObservationGranularity.DAILY):
        self.effective_date = effective_date
        self.granularity = granularity
        self.calls = []

    def get(self, base, quote, requested_date, policy):
        self.calls.append((base, quote, requested_date, policy))
        effective = self.effective_date or requested_date
        return RateQuote(
            base_currency=base,
            quote_currency=quote,
            rate=Decimal("174.50"),
            requested_date=requested_date,
            effective_date=effective,
            fetched_at=datetime(2026, 9, 20, 8, tzinfo=UTC),
            provider_policy=DEFAULT_SOURCE_POLICY,
            provider_keys=("ecb",),
            historical=True,
            observation_granularity=self.granularity,
        )


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def reference_data(db):
    fi = Country.objects.create(iso2="FI", iso3="FIN", name="Finland")
    jp = Country.objects.create(iso2="JP", iso3="JPN", name="Japan")
    eur = Currency.objects.create(code="EUR", name="Euro", symbol="€", minor_units=2)
    jpy = Currency.objects.create(code="JPY", name="Japanese yen", symbol="¥", minor_units=0)
    fim = Currency.objects.create(
        code="FIM",
        name="Finnish markka",
        symbol="mk",
        minor_units=2,
        is_active=False,
        active_to=date(2001, 12, 31),
        coverage_from=date(1972, 1, 1),
        coverage_to=date(2001, 12, 31),
        coverage_to_is_terminal=True,
        coverage_source="test-frankfurter",
    )
    CountryCurrency.objects.create(
        country=fi,
        currency=fim,
        is_primary=True,
        valid_to=date(2001, 12, 31),
        source="test",
    )
    CountryCurrency.objects.create(
        country=fi,
        currency=eur,
        is_primary=True,
        valid_from=date(2002, 1, 1),
        source="test",
    )
    CountryCurrency.objects.create(
        country=jp,
        currency=jpy,
        is_primary=True,
        source="test",
    )
    return fi, jp, eur, jpy, fim


def payload(**overrides):
    values = {
        "amount": "100.00",
        "source_country": "FI",
        "source_currency": "EUR",
        "destination_country": "JP",
        "destination_currency": "JPY",
    }
    values.update(overrides)
    return values


@pytest.mark.django_db
def test_initial_page_does_not_request_rate(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.get(reverse("converter"))

    assert response.status_code == 200
    assert b'id="conversion-result-region"' in response.content
    # The page asks for the newest rate itself, once it has been drawn.
    assert b'hx-trigger="live-rate, load"' in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_context_identity_is_presented_once_before_enhancement(client, reference_data):
    response = client.get(reverse("converter"))

    assert response.status_code == 200
    assert b'class="qa-workspace__identity"' not in response.content
    text = " ".join(response.content.decode().split())
    assert re.search(r'id="current-source-title"> ?Source ?</p>', text)
    assert re.search(r'id="current-destination-title"> ?Destination ?</p>', text)
    assert b'id="source-picker-trigger"' in response.content
    assert b'id="destination-picker-trigger"' in response.content


@pytest.mark.django_db
def test_initial_converter_page_has_bounded_query_count(client, reference_data):
    with (
        patch(
            "apps.exchange.web.gateways.load_fx_runtime_config",
            return_value=SimpleNamespace(build_provider=lambda: None),
        ),
        CaptureQueriesContext(connection) as captured,
    ):
        response = client.get(reverse("converter"))

    assert response.status_code == 200
    # Six for the places, two for the rate that is kept here.
    assert len(captured) <= 8


@pytest.mark.django_db
def test_htmx_conversion_returns_fragment_and_pushes_bookmarkable_url(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"<html" not in response.content
    assert b'id="current-conversion-result"' in response.content
    assert b"17450" in response.content
    assert b"18 Sep 2026" in response.content
    assert b"Frankfurter" in response.content
    assert b"At a glance" not in response.content
    assert b"This is a reference rate." in response.content
    assert response["HX-Push-Url"].startswith("/?convert=1&")
    assert "HX-Request" in response.get("Vary", "")
    assert b"Share conversion" in response.content
    assert b"/share/conversion/?snapshot=" in response.content
    assert len(gateway.calls) == 1


@pytest.mark.django_db
def test_city_scoped_conversion_pushes_city_into_bookmarkable_url(client, reference_data):
    _fi, jp, _eur, _jpy, _fim = reference_data
    City.objects.create(country=jp, slug="tokyo", name="Tokyo")
    gateway = FakeGateway()

    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(destination_city_slug="tokyo"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert "destination_city_slug=tokyo" in response["HX-Push-Url"]
    assert len(gateway.calls) == 1


@pytest.mark.django_db
def test_full_post_redirects_to_bookmarkable_get(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(reverse("converter"), payload())

    assert response.status_code == 302
    assert response["Location"].startswith("/?convert=1&")


@pytest.mark.django_db
def test_invalid_amount_never_asks_the_provider(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(amount="-1"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b"zero or a positive amount" in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_same_currency_uses_exact_one_without_gateway_call(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(
                destination_country="",
                destination_currency="EUR",
            ),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"100.00" in response.content
    assert b"Exact same-currency rate" in response.content
    assert b"equals" in response.content
    assert b'data-summary-kind="identity"' in response.content
    assert b"No exchange-rate lookup is needed because both sides use EUR" in response.content
    assert b"Last synced" not in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_stale_result_is_explicitly_labelled(client, reference_data):
    with patch(
        "apps.exchange.views.build_latest_quote_gateway",
        return_value=FakeGateway(stale=True),
    ):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    assert b"Last saved rate" in response.content
    assert b"so this uses the last one we saved" in response.content
    assert b"Retry reference rate" in response.content


@pytest.mark.django_db
def test_provider_unavailable_preserves_form_without_numeric_result(client, reference_data):
    with patch(
        "apps.exchange.views.build_latest_quote_gateway",
        return_value=UnavailableGateway(),
    ):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    assert response.status_code == 503
    assert b"temporarily unavailable" in response.content
    assert b'value="100.00"' in response.content
    assert b"current-conversion-result" not in response.content


@pytest.mark.django_db
def test_unrepresentable_provider_result_returns_controlled_502(client, reference_data):
    with patch(
        "apps.exchange.views.build_latest_quote_gateway",
        return_value=UnrepresentableGateway(),
    ):
        response = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    assert response.status_code == 502
    assert b"rate source returned unusable data" in response.content
    assert b"current-conversion-result" not in response.content


@pytest.mark.django_db
def test_swap_before_first_conversion_does_not_request_rate(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(action="swap", conversion_active="0"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"Japan" in response.content
    assert b"Finland" in response.content
    assert b'value="100.00"' in response.content
    assert b"current-conversion-result" not in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_swap_after_success_refreshes_the_swapped_pair(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(action="swap", conversion_active="1"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"current-conversion-result" in response.content
    assert gateway.calls[0][0:2] == ("JPY", "EUR")


@pytest.mark.django_db
def test_picker_search_matches_country_currency_name_and_code(client, reference_data):
    response = client.get(reverse("picker_options"), {"side": "destination", "q": "yen"})

    assert response.status_code == 200
    assert b"Japanese yen" in response.content
    assert b'data-currency-code="JPY"' in response.content


@pytest.mark.django_db
def test_invalid_deep_link_currency_is_validation_state_not_500(client, reference_data):
    with patch("apps.exchange.views.build_latest_quote_gateway") as factory:
        response = client.get(
            reverse("converter"),
            {
                "convert": "1",
                **payload(destination_currency="ZZZ"),
            },
        )

    assert response.status_code == 200
    assert b"Choose one from the list" in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_htmx_response_varies_on_history_restore_header(client, reference_data):
    response = client.get(reverse("converter"), HTTP_HX_REQUEST="true")

    vary = response.get("Vary", "")
    assert "HX-Request" in vary
    assert "HX-History-Restore-Request" in vary


@pytest.mark.django_db
def test_multiple_validation_errors_render_linked_summary(client, reference_data):
    with patch("apps.exchange.views.build_latest_quote_gateway") as factory:
        response = client.post(
            reverse("converter"),
            payload(amount="-1", destination_currency="ZZZ"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b"Check these fields" in response.content
    assert b'href="#id_amount"' in response.content
    assert b'href="#id_destination_currency"' in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_failed_active_refresh_keeps_enhanced_mode_enabled(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(amount="-1", conversion_active="1"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b'data-has-result="true"' in response.content
    assert b'name="conversion_active"' in response.content
    assert b'value="1"' in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_failed_active_htmx_refresh_emits_preserve_placeholder(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(amount="-1", conversion_active="1"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b'id="conversion-result-region"' in response.content
    assert b'hx-preserve="true"' in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_successful_active_htmx_refresh_never_emits_preserve_placeholder(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(conversion_active="1"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b'id="current-conversion-result"' in response.content
    assert b'hx-preserve="true"' not in response.content


@pytest.mark.django_db
def test_historical_htmx_conversion_preserves_requested_and_observation_dates(
    client, reference_data
):
    gateway = FakeHistoricalGateway()
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="1998-06-15"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"Historical reference" in response.content
    assert b"not what it could buy" in response.content
    # The rate is of the very day that was asked for, so the day is named once.
    assert b"You asked for" not in response.content
    assert b"15 Jun 1998" in response.content
    assert b"Date of the rate" in response.content
    assert "rate_mode=historical" in response["HX-Push-Url"]
    assert "requested_date=1998-06-15" in response["HX-Push-Url"]
    assert gateway.calls[0][2] == date(1998, 6, 15)
    assert b"Finland used Finnish markka" in response.content
    assert b"Use FIM" in response.content
    assert b"This result uses EUR." in response.content


@pytest.mark.django_db
def test_historical_previous_observation_is_explicit(client, reference_data):
    gateway = FakeHistoricalGateway(effective_date=date(1998, 6, 12))
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="1998-06-14"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"Nearest earlier rate" in response.content
    assert b"14 Jun 1998" in response.content
    assert b"12 Jun 1998" in response.content


@pytest.mark.django_db
def test_future_historical_date_never_builds_provider_gateway(client, reference_data):
    with patch("apps.exchange.views.build_historical_quote_gateway") as factory:
        response = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="2999-01-01"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b"Historical date cannot be in the future" in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_historical_picker_exposes_archived_currency_for_selected_date(client, reference_data):
    response = client.get(
        reverse("picker_options"),
        {
            "side": "source",
            "q": "markka",
            "rate_mode": "historical",
            "requested_date": "1998-06-15",
        },
    )

    assert response.status_code == 200
    assert b"Finnish markka" in response.content
    assert b"FIM" in response.content


@pytest.mark.django_db
def test_current_picker_keeps_archived_currency_hidden(client, reference_data):
    response = client.get(
        reverse("picker_options"),
        {"side": "source", "q": "markka"},
    )

    assert response.status_code == 200
    assert b"Finnish markka" not in response.content


@pytest.mark.django_db
def test_historical_currency_suggestion_action_replays_conversion_with_suggested_code(
    client, reference_data
):
    gateway = FakeHistoricalGateway()
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(
                rate_mode="historical",
                requested_date="1998-06-15",
                historical_currency_action="source:FIM",
            ),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert gateway.calls[0][0:2] == ("FIM", "JPY")
    assert b"Finnish markka" in response.content
    assert b"Use FIM" not in response.content


@pytest.mark.django_db
def test_retired_currency_is_out_of_coverage_before_provider_call(client, reference_data):
    with patch("apps.exchange.views.build_historical_quote_gateway") as factory:
        response = client.post(
            reverse("converter"),
            payload(
                rate_mode="historical",
                requested_date="2002-01-01",
                source_currency="FIM",
            ),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b"There was no FIM on that day." in response.content
    assert b"FIM was in use until 31 Dec 2001." in response.content
    assert b"Retry reference rate" not in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_provider_coverage_start_blocks_request_before_provider_call(client, reference_data):
    eur = Currency.objects.get(code="EUR")
    eur.coverage_from = date(2000, 1, 1)
    eur.coverage_source = "test-frankfurter"
    eur.save(update_fields=["coverage_from", "coverage_source"])

    with patch("apps.exchange.views.build_historical_quote_gateway") as factory:
        response = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="1998-06-15"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b"Our EUR rates start on 1 Jan 2000." in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_monthly_historical_observation_never_claims_daily_precision(client, reference_data):
    gateway = FakeHistoricalGateway(
        effective_date=date(2026, 9, 1),
        granularity=ObservationGranularity.MONTHLY,
    )
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="2026-09-20"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"Monthly rate from the past" in response.content
    assert b"How often it is published" in response.content
    assert b"Monthly" in response.content
    assert b"Nearest earlier rate" not in response.content


@pytest.mark.django_db
def test_archived_currency_in_latest_mode_gets_transition_guidance_without_provider(
    client, reference_data
):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.get(
            reverse("converter"),
            {
                "convert": "1",
                **payload(source_currency="FIM"),
            },
        )

    assert response.status_code == 200
    assert b"Finnish markka (FIM) is no longer in use" in response.content
    assert b"to use it." in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_archived_currency_in_latest_mode_post_is_422_and_never_asks_provider(
    client, reference_data
):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(source_country="", source_currency="FIM"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b"Finnish markka (FIM) is no longer in use" in response.content
    assert gateway.calls == []


@pytest.mark.django_db
def test_the_way_back_to_today_turns_old_money_into_the_present_one(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(source_country="FI", source_currency="FIM"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert [call[:2] for call in gateway.calls] == [("EUR", "JPY")]


@pytest.mark.django_db
def test_historical_deep_link_reproduces_requested_state(client, reference_data):
    gateway = FakeHistoricalGateway(effective_date=date(1998, 6, 12))
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=gateway):
        response = client.get(
            reverse("converter"),
            {
                "convert": "1",
                "amount": "100.00",
                "source_country": "FI",
                "source_currency": "FIM",
                "destination_country": "JP",
                "destination_currency": "JPY",
                "rate_mode": "historical",
                "requested_date": "1998-06-15",
            },
        )

    assert response.status_code == 200
    assert b"<html" in response.content
    assert b"Finnish markka" in response.content
    assert b"15 Jun 1998" in response.content
    assert b"12 Jun 1998" in response.content
    assert b"Nearest earlier rate" in response.content
    assert gateway.calls == [("FIM", "JPY", date(1998, 6, 15), DEFAULT_SOURCE_POLICY)]


@pytest.mark.django_db
def test_historical_full_post_redirect_deep_link_preserves_date_and_archived_currency(
    client, reference_data
):
    gateway = FakeHistoricalGateway()
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(
                rate_mode="historical",
                requested_date="1998-06-15",
                source_currency="FIM",
            ),
        )

    assert response.status_code == 302
    location = response["Location"]
    assert "source_currency=FIM" in location
    assert "rate_mode=historical" in location
    assert "requested_date=1998-06-15" in location


@pytest.mark.django_db
def test_historical_htmx_and_full_get_render_equivalent_numeric_semantics(client, reference_data):
    htmx_gateway = FakeHistoricalGateway(effective_date=date(1998, 6, 12))
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=htmx_gateway):
        fragment = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="1998-06-15"),
            HTTP_HX_REQUEST="true",
        )

    full_gateway = FakeHistoricalGateway(effective_date=date(1998, 6, 12))
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=full_gateway):
        full = client.get(
            reverse("converter"),
            {
                "convert": "1",
                **payload(rate_mode="historical", requested_date="1998-06-15"),
            },
        )

    for response in (fragment, full):
        assert response.status_code == 200
        assert b"17450" in response.content
        assert b"15 Jun 1998" in response.content
        assert b"12 Jun 1998" in response.content
        assert b"Nearest earlier rate" in response.content


@pytest.mark.django_db
def test_current_conversion_distinguishes_degraded_context_from_empty_context(
    client,
    reference_data,
):
    def degraded_money_context(
        *,
        conversion,
        destination_country_code,
        destination_city_slug="",
        as_of,
        **_kwargs,
    ):
        return MoneyContext(
            conversion=conversion,
            destination_country_code=destination_country_code,
            destination_city_slug=destination_city_slug,
            as_of=as_of,
            destination_context=None,
            destination_state=MoneyContextState.DEGRADED,
        )

    with (
        patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()),
        patch(
            "apps.exchange.application.build_money_context",
            side_effect=degraded_money_context,
        ),
    ):
        response = client.post(
            reverse("converter"),
            payload(),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b'id="current-conversion-result"' in response.content
    assert b"Local money context is temporarily unavailable." in response.content
    assert b"we do not guess them" in response.content
    assert b"context is being reviewed" not in response.content


@pytest.mark.django_db
def test_favourite_lookup_failure_does_not_break_successful_conversion(
    client, reference_data, django_user_model, caplog
):
    user = django_user_model.objects.create_user(username="member", password="secret")
    client.force_login(user)

    with (
        patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()),
        patch(
            "apps.exchange.views.is_user_favourite",
            side_effect=DatabaseError("database unavailable"),
        ),
        caplog.at_level("WARNING", logger="cultural_currency.exchange"),
    ):
        response = client.post(
            reverse("converter"),
            payload(),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b'id="current-conversion-result"' in response.content
    assert b'data-account-saved="false"' in response.content
    assert any(record.msg == "Account favourite lookup failed" for record in caplog.records)


@pytest.mark.django_db
def test_historical_series_page_uses_bounded_one_year_range(client, reference_data):
    gateway = FakeSeriesGateway()
    with (
        patch("apps.exchange.views.build_historical_series_gateway", return_value=gateway),
        patch("apps.exchange.views.build_historical_quote_gateway") as quote_factory,
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "requested_date": "2026-09-20",
                "period": "1y",
            },
        )

    assert response.status_code == 200
    assert b"How the rate has changed" in response.content
    assert b"EUR" in response.content
    assert b"JPY" in response.content
    assert b"Show every rate" in response.content
    assert b"178.4" in response.content
    assert b"170.25" in response.content
    assert len(gateway.calls) == 1
    assert gateway.calls[0][2] == date(2025, 9, 18)
    assert gateway.calls[0][3] == date(2026, 9, 18)
    assert gateway.calls[0][4] is RateSeriesGrouping.DAILY
    quote_factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_rejects_inconsistent_requested_date_before_provider(
    client, reference_data
):
    with patch("apps.exchange.views.build_historical_series_gateway") as factory:
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2020-09-18",
                "requested_date": "2020-09-17",
                "period": "1y",
            },
        )

    assert response.status_code == 422
    assert b"We cannot draw this chart." in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_observation_gap_is_a_validation_state(client, reference_data):
    with patch(
        "apps.exchange.views.get_rate_series",
        side_effect=HistoricalObservationUnavailable("outside accepted gap"),
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
            },
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 422
    assert b"The chart cannot be shown for this date." in response.content
    assert b"Your conversion is not changed." in response.content


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("period", "unit"), [("5y", "The average of a week"), ("10y", "The average of a month")]
)
def test_a_long_chart_shows_averages_and_the_day_keeps_its_own_rate(
    client, reference_data, period, unit
):
    """The point of a week is not the rate of a day, so "then" asks for that day itself."""

    historical = FakeHistoricalGateway()
    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=HistoricalSeriesGateway(DeterministicTestFxProvider()),
        ),
        patch("apps.exchange.views.build_historical_quote_gateway", return_value=historical),
        patch("apps.exchange.views.build_latest_quote_gateway", return_value=FakeGateway()),
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": period,
                "amount": "100",
            },
        )

    page = response.content.decode()
    assert response.status_code == 200
    assert unit in page
    assert "was on average" in page
    assert "it has no exact rate for that day" in page
    assert "The same sum, then and now" in page
    assert [call[2].isoformat() for call in historical.calls] == ["2026-09-18"]


@pytest.mark.django_db
def test_a_sum_below_the_smallest_coin_is_not_shown_as_nothing(client, reference_data):
    class SmallCoins(FakeGateway):
        def get(self, *args, **kwargs):
            quote, stale = super().get(*args, **kwargs)
            return replace(quote, rate=Decimal("0.0007")), stale

    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=SmallCoins()):
        response = client.post(
            reverse("converter"),
            {
                "amount": "1",
                "source_country": "JP",
                "source_currency": "JPY",
                "destination_country": "FI",
                "destination_currency": "EUR",
                "rate_mode": "latest",
            },
            HTTP_HX_REQUEST="true",
        )

    page = " ".join(response.content.decode().split())
    assert "1 JPY is less than 0.01 EUR." in page
    assert "0.00 EUR" not in page


@pytest.mark.django_db
def test_historical_series_htmx_returns_fragment(client, reference_data):
    gateway = FakeSeriesGateway()
    with patch("apps.exchange.views.build_historical_series_gateway", return_value=gateway):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
            },
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"<html" not in response.content
    assert b'id="historical-trend"' in response.content
    assert "HX-Request" in response.get("Vary", "")
    assert b"Show every rate" in response.content


@pytest.mark.django_db
def test_custom_historical_series_range_preserves_selected_observation(client, reference_data):
    gateway = FakeSeriesGateway()
    with patch("apps.exchange.views.build_historical_series_gateway", return_value=gateway):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "custom",
                "start_date": "2024-01-01",
                "end_date": "2026-09-18",
            },
        )

    assert response.status_code == 200
    assert gateway.calls[0][2] == date(2024, 1, 1)
    assert gateway.calls[0][3] == date(2026, 9, 18)
    assert gateway.calls[0][4] is RateSeriesGrouping.WEEK


@pytest.mark.django_db
def test_invalid_historical_series_range_never_builds_provider(client, reference_data):
    with patch("apps.exchange.views.build_historical_series_gateway") as factory:
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "custom",
                "start_date": "2010-01-01",
                "end_date": "2026-09-18",
            },
        )

    assert response.status_code == 422
    assert b"We cannot draw this chart." in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_provider_failure_keeps_single_date_conversion_independent(
    client, reference_data
):
    with patch(
        "apps.exchange.views.build_historical_series_gateway",
        return_value=UnavailableGateway(),
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
            },
        )

    assert response.status_code == 503
    assert b"We cannot show the chart right now." in response.content
    assert b"Your conversion is not changed." in response.content


@pytest.mark.django_db
def test_historical_conversion_keeps_the_table_of_its_date_and_offers_prices_of_today(
    client, reference_data
):
    gateway = FakeHistoricalGateway(effective_date=date(1998, 6, 12))
    with patch("apps.exchange.views.build_historical_quote_gateway", return_value=gateway):
        response = client.post(
            reverse("converter"),
            payload(rate_mode="historical", requested_date="1998-06-14"),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    # The line and the table of that time stand under the converter, not behind another link.
    assert b'id="rate-history"' in response.content
    assert b"Show the chart" not in response.content
    assert re.search(rb'<option value="1998"\s+selected>', response.content)

    content = response.content
    assert b'class="qa-destination-context"' not in content
    assert b"Prices and paying in Japan today" in content
    result_index = content.index(b'id="current-conversion-result"')
    story_index = content.index(b'class="qa-cultural-portal"')
    current_context_index = content.index(b'id="current-destination-context-entry-title"')
    save_index = content.index(b'class="qa-local-save-control"')
    assert result_index < story_index < current_context_index < save_index


@pytest.mark.django_db
def test_same_currency_historical_result_does_not_offer_redundant_trend(client, reference_data):
    with patch("apps.exchange.views.build_historical_quote_gateway") as factory:
        response = client.post(
            reverse("converter"),
            payload(
                rate_mode="historical",
                requested_date="1998-06-14",
                destination_country="FI",
                destination_currency="EUR",
            ),
            HTTP_HX_REQUEST="true",
        )

    assert response.status_code == 200
    assert b"Historical exact 1:1" in response.content
    assert b"Show the chart" not in response.content
    factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_amount_builds_then_now_from_series_observation(client, reference_data):
    series_gateway = FakeSeriesGateway()
    latest_gateway = FakeGateway()
    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=series_gateway,
        ),
        patch(
            "apps.exchange.views.build_latest_quote_gateway",
            return_value=latest_gateway,
        ),
        patch("apps.exchange.views.build_historical_quote_gateway") as historical_factory,
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"The same sum, then and now" in response.content
    assert b"The newest rate" in response.content
    assert len(latest_gateway.calls) == 1
    historical_factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_then_now_renders_scoped_archival_media(client, reference_data):
    jpy = Currency.objects.get(code="JPY")
    MediaAsset.objects.create(
        kind=MediaKind.ARCHIVAL_PHOTO,
        source_kind=MediaSourceKind.WIKIMEDIA_COMMONS,
        role=MediaRole.COMPARISON_THEN,
        currency=jpy,
        title="Tokyo street archive",
        alt_text="A sourced archival street photograph from Tokyo in 1998.",
        storage_file="sourced/jpy-1998.webp",
        width=1500,
        height=1000,
        aspect_ratio="1500 / 1000",
        valid_from=date(1998, 1, 1),
        valid_to=date(1998, 12, 31),
        date_precision=DatePrecision.YEAR,
        source_name="Wikimedia Commons",
        source_url="https://commons.wikimedia.org/wiki/File:Example.jpg",
        creator="Example photographer",
        licence_id="CC BY-SA 4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
        rights_statement="CC BY-SA 4.0",
        attribution_text="Example photographer · CC BY-SA 4.0",
        status=MediaStatus.PUBLISHED,
    )
    MediaAsset.objects.create(
        kind=MediaKind.CONTEMPORARY_PHOTO,
        source_kind=MediaSourceKind.WIKIMEDIA_COMMONS,
        role=MediaRole.COMPARISON_NOW,
        currency=jpy,
        title="Tokyo current street",
        alt_text="A sourced contemporary street photograph from Tokyo.",
        storage_file="sourced/jpy-now.webp",
        width=1500,
        height=1000,
        aspect_ratio="1500 / 1000",
        source_name="Wikimedia Commons",
        source_url="https://commons.wikimedia.org/wiki/File:Now.jpg",
        creator="Current photographer",
        licence_id="CC BY-SA 4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
        rights_statement="CC BY-SA 4.0",
        attribution_text="Current photographer · CC BY-SA 4.0",
        status=MediaStatus.PUBLISHED,
    )
    MediaAsset.objects.create(
        kind=MediaKind.ARCHIVAL_PHOTO,
        source_kind=MediaSourceKind.WIKIMEDIA_COMMONS,
        role=MediaRole.HISTORICAL_TIMELINE,
        currency=jpy,
        title="Tokyo timeline archive",
        alt_text="A sourced historical timeline photograph from Tokyo in 1998.",
        storage_file="sourced/jpy-timeline-1998.webp",
        width=1500,
        height=1000,
        aspect_ratio="1500 / 1000",
        valid_from=date(1998, 1, 1),
        valid_to=date(1998, 12, 31),
        date_precision=DatePrecision.YEAR,
        source_name="Wikimedia Commons",
        source_url="https://commons.wikimedia.org/wiki/File:Timeline.jpg",
        creator="Timeline photographer",
        licence_id="CC BY-SA 4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
        rights_statement="CC BY-SA 4.0",
        attribution_text="Timeline photographer · CC BY-SA 4.0",
        status=MediaStatus.PUBLISHED,
    )

    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=FakeSeriesGateway(),
        ),
        patch(
            "apps.exchange.views.build_latest_quote_gateway",
            return_value=FakeGateway(),
        ),
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "1998-06-15",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"The same sum, then and now" in response.content
    assert b"A sourced archival street photograph from Tokyo in 1998." in response.content
    assert b"A sourced contemporary street photograph from Tokyo." in response.content
    assert b"A sourced historical timeline photograph from Tokyo in 1998." in response.content
    assert b"A picture of the time" in response.content
    assert b"Example photographer" in response.content
    assert b"Current photographer" in response.content
    assert b"Timeline photographer" in response.content
    assert b"CC BY-SA 4.0" in response.content
    assert b'loading="lazy"' in response.content


@pytest.mark.django_db
def test_historical_series_media_failure_does_not_break_then_now(client, reference_data):
    def unavailable(*args, **kwargs):
        raise DatabaseError("media lookup unavailable")

    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=FakeSeriesGateway(),
        ),
        patch(
            "apps.exchange.views.build_latest_quote_gateway",
            return_value=FakeGateway(),
        ),
        patch("apps.exchange.web.history.select_media_for_display", unavailable),
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"The same sum, then and now" in response.content
    assert b"How the rate has changed" in response.content


@pytest.mark.django_db
def test_historical_series_latest_comparison_failure_is_non_fatal(client, reference_data):
    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=FakeSeriesGateway(),
        ),
        patch(
            "apps.exchange.views.build_latest_quote_gateway",
            return_value=UnavailableGateway(),
        ),
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"We cannot compare with the newest rate right now." in response.content
    assert b"How the rate has changed" in response.content


@pytest.mark.django_db
def test_historical_series_unrepresentable_latest_comparison_is_non_fatal(client, reference_data):
    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=FakeSeriesGateway(),
        ),
        patch(
            "apps.exchange.views.build_latest_quote_gateway",
            return_value=UnrepresentableGateway(),
        ),
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"One of the two rates is too small to compare." in response.content
    assert b"How the rate has changed" in response.content


@pytest.mark.django_db
def test_historical_series_unrepresentable_selected_rate_is_non_fatal(client, reference_data):
    class UnrepresentableSeriesGateway(FakeSeriesGateway):
        def get(self, base, quote, start_date, end_date, grouping, policy, *, now):
            self.calls.append((base, quote, start_date, end_date, grouping, policy, now))
            return (
                RateSeries(
                    base_currency=base,
                    quote_currency=quote,
                    start_date=start_date,
                    end_date=end_date,
                    grouping=grouping,
                    points=(
                        RateSeriesPoint(start_date, Decimal("170.25"), ("ecb",)),
                        RateSeriesPoint(end_date, Decimal("1E+50"), ("ecb",)),
                    ),
                    fetched_at=datetime(2026, 9, 20, 8, tzinfo=UTC),
                    provider_policy=policy,
                    observation_granularity=ObservationGranularity.DAILY,
                ),
                False,
            )

    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=UnrepresentableSeriesGateway(),
        ),
        patch("apps.exchange.views.build_latest_quote_gateway") as latest_factory,
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"The rate of that day is too small to compare." in response.content
    assert b"How the rate has changed" in response.content
    latest_factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_invalid_comparison_amount_keeps_trend_valid(client, reference_data):
    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=FakeSeriesGateway(),
        ),
        patch("apps.exchange.views.build_latest_quote_gateway") as latest_factory,
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
                "amount": "12.345",
            },
        )

    assert response.status_code == 200
    assert b"amount is invalid" in response.content
    latest_factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_archived_pair_skips_latest_comparison(client, reference_data):
    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=FakeSeriesGateway(),
        ),
        patch("apps.exchange.views.build_latest_quote_gateway") as latest_factory,
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "FIM",
                "quote": "JPY",
                "selected_date": "1998-06-15",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"FIM is no longer in use" in response.content
    assert b"There is no rate for today" in response.content
    latest_factory.assert_not_called()


@pytest.mark.django_db
def test_historical_series_missing_exact_selected_point_degrades_to_notice(client, reference_data):
    class MissingSelectedSeriesGateway(FakeSeriesGateway):
        def get(self, base, quote, start_date, end_date, grouping, policy, *, now):
            self.calls.append((base, quote, start_date, end_date, grouping, policy, now))
            return (
                RateSeries(
                    base_currency=base,
                    quote_currency=quote,
                    start_date=start_date,
                    end_date=end_date,
                    grouping=grouping,
                    points=(RateSeriesPoint(start_date, Decimal("170.25"), ("ecb",)),),
                    fetched_at=datetime(2026, 9, 20, 8, tzinfo=UTC),
                    provider_policy=policy,
                    observation_granularity=ObservationGranularity.DAILY,
                ),
                False,
            )

    with (
        patch(
            "apps.exchange.views.build_historical_series_gateway",
            return_value=MissingSelectedSeriesGateway(),
        ),
        patch("apps.exchange.views.build_latest_quote_gateway") as latest_factory,
    ):
        response = client.get(
            reverse("historical_series"),
            {
                "base": "EUR",
                "quote": "JPY",
                "selected_date": "2026-09-18",
                "period": "1y",
                "amount": "100.00",
            },
        )

    assert response.status_code == 200
    assert b"the chosen date is not in this chart" in response.content
    latest_factory.assert_not_called()
