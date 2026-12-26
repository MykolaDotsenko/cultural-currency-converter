"""The last rates in the database answer when the cache is empty and the service is silent."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.db import DatabaseError
from django.urls import reverse

from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, RateQuote
from apps.exchange.last_rates import LastRateStore
from apps.exchange.models import LastRate
from apps.exchange.providers.base import (
    FxProviderTimeout,
    FxProviderUnavailable,
    FxProviderUnsupportedPair,
)
from apps.exchange.providers.deterministic_test import DeterministicTestFxProvider
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
RATES = {"JPY": "175", "USD": "1.25", "UAH": "50", "IDR": "20000", "GBP": "0.8"}


def _quote(base, quote, rate, *, now=NOW, day=None):
    return RateQuote(
        base_currency=base,
        quote_currency=quote,
        rate=Decimal(rate),
        requested_date=None,
        effective_date=day or now.date(),
        fetched_at=now,
        provider_policy=DEFAULT_SOURCE_POLICY,
        provider_keys=("ecb",),
        historical=False,
    )


class Service:
    """A rate service that can be switched off."""

    def __init__(self, *, now=NOW):
        self.now, self.on, self.asked = now, True, []

    def _check(self, base, quotes):
        self.asked.append((base, tuple(quotes)))
        if not self.on:
            raise FxProviderTimeout("no answer")

    def latest_quote(self, base, quote, policy):
        self._check(base, [quote])
        home = Decimal(RATES.get(base, "1"))
        return _quote(base, quote, Decimal(RATES.get(quote, "1")) / home, now=self.now)

    def latest_quotes(self, base, quotes, policy):
        self._check(base, quotes)
        return {
            code: _quote(base, code, RATES[code], now=self.now) for code in quotes if code in RATES
        }


@pytest.fixture(autouse=True)
def _empty_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def _countries(db):
    call_command("seed_reference_data", verbosity=0)


def _gateway(service):
    return LatestQuoteGateway(service, last_rates=LastRateStore())


def test_a_rate_survives_an_empty_cache_and_a_silent_service():
    service = Service()
    _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    cache.clear()
    service.on = False

    later = NOW + timedelta(days=2)
    quote, stale = _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=later)

    assert (quote.rate, stale, quote.effective_date) == (Decimal(175), True, date(2026, 12, 25))


def test_a_recent_rate_is_used_without_asking_again():
    service = Service()
    _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    cache.clear()
    service.asked.clear()

    _, stale = _gateway(service).get(
        "EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW + timedelta(hours=1)
    )

    assert not stale
    assert service.asked == []


def test_a_rate_older_than_a_week_is_never_shown():
    service = Service()
    _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    cache.clear()
    service.on = False
    later = NOW + timedelta(days=8)

    with pytest.raises(FxProviderUnavailable):
        _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=later)
    assert _gateway(service).stored("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=later) is None


@pytest.mark.usefixtures("_countries")
def test_one_answer_makes_every_other_pair_ready():
    service = Service()
    _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    cache.clear()
    service.on = False
    gateway = _gateway(service)

    dollars, stale = gateway.get("USD", "UAH", DEFAULT_SOURCE_POLICY, now=NOW)
    assert (dollars.rate, stale) == (Decimal(40), True)
    assert dollars.provider_keys == ("ecb",)
    assert gateway.stored("GBP", "EUR", DEFAULT_SOURCE_POLICY, now=NOW).rate == Decimal("1.25")
    # A very small part of a dollar keeps its figures.
    rupiah = gateway.stored("IDR", "USD", DEFAULT_SOURCE_POLICY, now=NOW)
    assert rupiah.rate == Decimal("0.0000625")


@pytest.mark.usefixtures("_countries")
def test_the_table_is_read_once_a_day():
    service = Service()
    _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    _gateway(service).get("EUR", "USD", DEFAULT_SOURCE_POLICY, now=NOW)
    tables = [asked for asked in service.asked if len(asked[1]) > 1]
    assert len(tables) == 1
    # Money that no country uses any more has no rate of today.
    assert "DEM" not in tables[0][1]
    assert LastRate.objects.filter(base="EUR").count() == len(RATES)


@pytest.mark.usefixtures("_countries")
@pytest.mark.usefixtures("_countries")
def test_one_currency_the_service_forgot_does_not_cost_the_whole_table():
    class Forgetful(Service):
        def latest_quotes(self, base, quotes, policy):
            if "HUF" in quotes:
                raise FxProviderUnsupportedPair("HUF is not known")
            return super().latest_quotes(base, quotes, policy)

    read = LastRateStore().fill_table(Forgetful(), now=NOW, good_for=timedelta(hours=6))

    assert read == len(RATES)
    assert LastRate.objects.count() == read


@pytest.mark.usefixtures("_countries")
def test_the_test_service_leaves_out_what_it_does_not_know():
    read = LastRateStore().fill_table(
        DeterministicTestFxProvider(), now=NOW, good_for=timedelta(hours=6)
    )

    assert read > 20


def test_a_failed_table_does_not_spoil_the_answer():
    service = Service()

    def broken(*_args):
        raise FxProviderTimeout("no answer")

    service.latest_quotes = broken
    quote, stale = _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    assert (quote.rate, stale) == (Decimal(175), False)


@pytest.mark.usefixtures("_countries")
def test_many_rates_come_from_the_table_when_the_service_is_silent():
    service = Service()
    _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    cache.clear()
    service.on = False

    found = _gateway(service).get_many("USD", ["UAH", "JPY", "EUR"], DEFAULT_SOURCE_POLICY, now=NOW)

    assert {code: quote.rate for code, (quote, _stale) in found.items()} == {
        "UAH": Decimal(40),
        "JPY": Decimal(140),
        "EUR": Decimal("0.8"),
    }
    assert all(stale for _, stale in found.values())


@pytest.mark.usefixtures("_countries")
def test_a_silent_service_is_not_waited_for_on_every_page():
    service = Service()
    _gateway(service).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    cache.clear()
    service.on = False
    _gateway(service).get("USD", "UAH", DEFAULT_SOURCE_POLICY, now=NOW)
    service.asked.clear()

    _gateway(service).get("USD", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    _gateway(service).get_many("GBP", ["UAH", "JPY"], DEFAULT_SOURCE_POLICY, now=NOW)
    assert service.asked == []


def test_a_broken_database_never_breaks_a_rate(monkeypatch):
    def broken(*_args, **_kwargs):
        raise DatabaseError("gone")

    monkeypatch.setattr(LastRate.objects, "filter", broken)
    monkeypatch.setattr(LastRate.objects, "bulk_create", broken)
    quote, stale = _gateway(Service()).get("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW)
    assert (quote.rate, stale) == (Decimal(175), False)


def test_a_damaged_row_is_ignored():
    LastRate.objects.create(
        base="EUR",
        quote="JPY",
        policy="blend:all:attr",
        payload={"rate": "nonsense"},
        fetched_at=NOW,
    )
    assert _gateway(Service()).stored("EUR", "JPY", DEFAULT_SOURCE_POLICY, now=NOW) is None


@pytest.mark.usefixtures("_countries")
def test_the_converter_answers_with_a_dated_rate_during_an_outage(client, monkeypatch):
    now = datetime.now(UTC)
    service = Service(now=now - timedelta(days=1))
    monkeypatch.setattr(
        "apps.exchange.config.FxRuntimeConfig.build_provider", lambda _self: service
    )
    LastRateStore().keep(service.latest_quotes("EUR", list(RATES), DEFAULT_SOURCE_POLICY).values())
    service.on = False

    page = client.get(
        reverse("converter"),
        {"convert": 1, "amount": 100, "source_currency": "USD", "destination_currency": "UAH"},
    ).content.decode()

    assert "4000.00 UAH" in page
    assert "this is the last one we saved" in page
