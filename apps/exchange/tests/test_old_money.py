"""Conversions for days before a currency, or its daily rates, began."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from django.core.management import call_command

from apps.countries.models import CountryCurrency, Currency
from apps.culture.rate_teaser import build_rate_teaser, money_country
from apps.exchange.domain import (
    DEFAULT_SOURCE_POLICY,
    HistoricalCurrencyMetadata,
    HistoricalOutOfCoverage,
    ObservationGranularity,
    RateQuote,
)
from apps.exchange.old_rates import MONTHLY_POLICY, daily_policy, rate_expected, rates_since
from apps.exchange.providers.base import FxProviderUnsupportedPair
from apps.exchange.services import quote_historical_conversion


class Gateway:
    """Daily rates for every pair except those in ``no_daily``."""

    def __init__(self, *no_daily):
        self.no_daily = no_daily
        self.calls = []

    def get(self, base, quote, requested_date, policy):
        self.calls.append((base, quote, policy))
        monthly = policy == MONTHLY_POLICY
        if not monthly and {base, quote} & set(self.no_daily):
            raise FxProviderUnsupportedPair("No daily rate.")
        return RateQuote(
            base_currency=base,
            quote_currency=quote,
            rate=Decimal("0.25"),
            requested_date=requested_date,
            effective_date=requested_date,
            fetched_at=datetime(2026, 12, 24, tzinfo=UTC),
            provider_policy=policy,
            provider_keys=("bis",) if monthly else ("fred",),
            historical=True,
            observation_granularity=(
                ObservationGranularity.MONTHLY if monthly else ObservationGranularity.DAILY
            ),
        )


def _money(code, **dates):
    return HistoricalCurrencyMetadata(code=code, **dates)


def _quote(base, quote, day, gateway):
    return quote_historical_conversion(
        amount=Decimal(100),
        base_currency=base.code,
        quote_currency=quote.code,
        quote_minor_units=2,
        requested_date=day,
        gateway=gateway,
        base_metadata=base,
        quote_metadata=quote,
    )


GBP = _money("GBP", coverage_from=date(1949, 12, 21))
JPY = _money("JPY", coverage_from=date(1969, 12, 1))
AUD = _money("AUD", active_from=date(1966, 2, 14), coverage_from=date(1971, 1, 4))
FIM = _money("FIM", active_to=date(2001, 12, 31), coverage_from=date(1972, 7, 17))


def test_a_month_end_rate_stands_in_when_daily_rates_start_later():
    gateway = Gateway()
    result = _quote(GBP, JPY, date(1965, 6, 15), gateway)

    assert result.quote.observation_granularity is ObservationGranularity.MONTHLY
    assert gateway.calls == [("GBP", "JPY", MONTHLY_POLICY)]


@pytest.mark.parametrize(
    ("base", "quote", "day", "source"),
    [
        ("PTE", "USD", date(1986, 6, 10), "bbk"),
        ("DEM", "PTE", date(1986, 1, 2), "bbk"),
        ("PTE", "USD", date(1985, 12, 31), None),
        ("PTE", "USD", date(1987, 1, 2), None),
        ("ESP", "USD", date(1986, 6, 10), None),
    ],
)
def test_the_escudo_of_1986_comes_from_the_source_that_has_it_right(base, quote, day, source):
    """The usual mix of that year halves it: one bank reported another unit."""

    policy = daily_policy(base, quote, day, day, otherwise=DEFAULT_SOURCE_POLICY)

    assert policy.provider_key == source


def test_a_chart_that_touches_1986_uses_one_source_for_the_whole_line():
    start, end = date(1984, 1, 1), date(1988, 12, 31)

    policy = daily_policy("PTE", "USD", start, end, otherwise=DEFAULT_SOURCE_POLICY)

    assert policy.provider_key == "bbk"


def test_a_daily_rate_is_always_preferred():
    gateway = Gateway()
    _quote(GBP, JPY, date(1975, 6, 13), gateway)

    assert gateway.calls == [("GBP", "JPY", DEFAULT_SOURCE_POLICY)]


def test_a_missing_daily_rate_falls_back_to_the_monthly_one():
    gateway = Gateway("JPY")
    _quote(GBP, JPY, date(1975, 6, 13), gateway)

    assert [policy for _base, _quote_code, policy in gateway.calls] == [
        DEFAULT_SOURCE_POLICY,
        MONTHLY_POLICY,
    ]


@pytest.mark.parametrize(
    ("base", "quote", "day"),
    [
        # The source restates pounds of 1965 as Australian dollars, which did not exist.
        (GBP, AUD, date(1965, 6, 15)),
        # The first month end after the change is 28 February 1966.
        (GBP, _money("AUD", coverage_from=date(1971, 1, 4)), date(1966, 2, 20)),
        # The source has no markka at all.
        (FIM, GBP, date(1965, 6, 15)),
    ],
)
def test_money_of_another_unit_is_never_restated(base, quote, day):
    gateway = Gateway()
    with pytest.raises(HistoricalOutOfCoverage):
        _quote(base, quote, day, gateway)
    assert gateway.calls == []


def test_the_first_day_of_a_pair_is_the_later_of_the_two():
    assert rates_since(FIM, AUD) == date(1972, 7, 17)
    assert rates_since(GBP, JPY) == date(1957, 1, 31)
    assert rates_since(GBP, AUD) == date(1966, 2, 28)
    assert rates_since(GBP, _money("THB")) is None

    assert rate_expected(FIM, AUD, date(1976, 12, 25))
    assert not rate_expected(FIM, AUD, date(1965, 6, 15))
    assert not rate_expected(FIM, AUD, date(2010, 1, 5))


@pytest.fixture
def places(db, settings):
    settings.VITE_DEV_SERVER_ENABLED = True
    call_command("seed_reference_data", verbosity=0)


def _ask(client, monkeypatch, gateway, *, path="/", **changes):
    monkeypatch.setattr("apps.exchange.views.build_historical_quote_gateway", lambda: gateway)
    return client.post(
        path,
        {
            "amount": "100",
            "source_country": "FI",
            "source_currency": "EUR",
            "destination_country": "AU",
            "destination_currency": "AUD",
            "rate_mode": "historical",
            "requested_date": "1976-12-25",
        }
        | changes,
        headers={"HX-Request": "true"},
    )


def test_a_country_of_1976_answers_in_its_own_money_at_once(client, places, monkeypatch):
    gateway = Gateway()
    response = _ask(client, monkeypatch, gateway)
    text = response.content.decode()

    assert response.status_code == 200
    assert [call[:2] for call in gateway.calls] == [("FIM", "AUD")]
    # The number stays and the money changes, so the page says so in plain words.
    assert (
        "Finland, 25 Dec 1976. The money then was the Finnish markka, so this is 100 FIM, "
        "not 100 EUR." in text
    )
    assert "FIM and AUD: rates since 17 Jul 1972." in text
    assert "There was no EUR" not in text
    # Whoever meant the euros can have them too.
    assert "What if you mean 100 EUR?" in text
    link = re.search(r'href="(/rates/[^"]+)"', text)[1].replace("&amp;", "&")
    assert "money=EUR" in link
    assert "€100 counts as 595 markkaa" in client.get(link).content.decode().replace("&nbsp;", " ")
    assert "source_currency=FIM" in response["HX-Push-Url"]


def test_both_countries_can_be_in_old_money(client, places, monkeypatch):
    gateway = Gateway()
    text = _ask(
        client,
        monkeypatch,
        gateway,
        source_country="DE",
        destination_country="IT",
        destination_currency="EUR",
    ).content.decode()

    assert gateway.calls[0][:2] == ("DEM", "ITL")
    assert "so this is 100 DEM, not 100 EUR." in text
    assert (
        "Italy, 25 Dec 1976. The money then was the Italian lira, so the answer is in ITL." in text
    )


def test_money_chosen_without_a_country_is_never_changed(client, places, monkeypatch):
    """Euros on their own do not say whose money it was."""

    gateway = Gateway()
    response = _ask(client, monkeypatch, gateway, source_country="")

    assert response.status_code == 422
    assert gateway.calls == []
    assert "There was no EUR on that day." in response.content.decode()


def test_old_money_gives_way_after_the_changeover(client, places, monkeypatch):
    gateway = Gateway()
    text = _ask(
        client, monkeypatch, gateway, source_currency="FIM", requested_date="2012-05-10"
    ).content.decode()

    assert gateway.calls[0][:2] == ("EUR", "AUD")
    assert "so this is 100 EUR, not 100 FIM." in text


def test_a_day_without_a_rate_leads_to_the_average_of_its_year(client, places, monkeypatch):
    response = _ask(client, monkeypatch, Gateway(), requested_date="1967-06-15")
    text = response.content.decode()

    assert response.status_code == 422
    assert "Convert 100 FIM to AUD" not in text
    assert "FIM and AUD: rates since 17 Jul 1972." in text
    assert "/time-machine/?country=FI&amp;year=1967" in text
    assert "See the average rate of 1967" in text
    link = re.search(r'href="(/rates/[^"]+)"', text)[1].replace("&amp;", "&")
    assert "money=FIM" in link
    assert client.get(link).status_code == 200


def test_an_old_monthly_rate_does_not_offer_an_empty_chart(client, places, monkeypatch):
    response = _ask(
        client,
        monkeypatch,
        Gateway(),
        source_country="GB",
        source_currency="GBP",
        destination_country="JP",
        destination_currency="JPY",
        requested_date="1965-06-15",
    )
    text = response.content.decode()

    assert response.status_code == 200
    assert "Monthly rate from the past" in text
    assert "See this rate in the past" not in text


@pytest.mark.parametrize("value", ["", "source", "elsewhere:FIM", "source:", ",,"])
def test_a_broken_choice_of_old_money_changes_nothing(client, places, monkeypatch, value):
    response = _ask(
        client, monkeypatch, Gateway(), source_country="", historical_currency_action=value
    )
    assert response.status_code == 422


def test_the_release_repairs_countries_that_had_no_old_money(places):
    CountryCurrency.objects.filter(country__iso2="DE", currency__code="DEM").delete()
    CountryCurrency.objects.filter(country__iso2="DE").update(valid_from=None)
    Currency.objects.filter(code="EUR").update(
        coverage_from=date(1999, 1, 4), coverage_fetched_at=datetime(2026, 12, 25, tzinfo=UTC)
    )
    call_command("seed_reference_data", verbosity=0)

    germany = CountryCurrency.objects.filter(country__iso2="DE").order_by("valid_from")
    assert [(link.currency.code, link.valid_from) for link in germany] == [
        ("DEM", date(1948, 6, 21)),
        ("EUR", date(2002, 1, 1)),
    ]
    # A synchronised date is newer than the one in the release.
    assert Currency.objects.get(code="EUR").coverage_from == date(1999, 1, 4)


def test_the_result_shows_how_the_same_sum_looked_in_other_years(client, places, monkeypatch):
    text = _ask(client, monkeypatch, Gateway()).content.decode().replace("\xa0", " ")

    assert "This rate through the years" in text
    assert "<polyline" in text
    # Nobody paid in markkaa in 2025, so the sum goes on in euros.
    assert re.search(r"100 markkaa came to A\$[\d.]+ in 1976\. As €16\.82, the same money", text)
    link = re.search(r'href="(/rates/[^"]+)">Choose any year', text)[1].replace("&amp;", "&")
    assert client.get(link).status_code == 200


@pytest.mark.parametrize(
    ("home", "there", "money"),
    [("AE", "US", "AED"), ("DE", "DE", "EUR"), ("KE", "US", "KES"), ("DE", "US", "GBP")],
)
def test_no_line_without_a_record_or_a_change(home, there, money):
    assert build_rate_teaser(home=home, there=there, amount=Decimal(100), money=money) is None


def test_a_currency_speaks_for_one_country():
    assert money_country("EUR", prefer=["IT"]) == "IT"
    assert money_country("EUR", prefer=["", "US"]) == "DE"
    assert money_country("DEM") == "DE"
    assert money_country("XXX") == ""
