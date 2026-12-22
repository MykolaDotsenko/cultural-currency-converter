from datetime import date

import pytest
from django.core.management import call_command

from apps.countries.models import Country, CountryCurrency, Currency


@pytest.mark.django_db
def test_reference_seed_persists_currency_minor_units():
    call_command("seed_reference_data")

    expected_minor_units = {
        "EUR": 2,
        "JPY": 0,
        "USD": 2,
        "SEK": 2,
        "DKK": 2,
        "NOK": 2,
        "SGD": 2,
        "CAD": 2,
        "NZD": 2,
        "FIM": 2,
    }
    assert {
        code: Currency.objects.get(code=code).minor_units for code in expected_minor_units
    } == expected_minor_units


@pytest.mark.django_db
def test_reference_seed_exposes_wave_one_current_primary_currencies():
    call_command("seed_reference_data")

    links = (
        CountryCurrency.objects.current(date(2026, 10, 1))
        .primary()
        .filter(country__iso2__in={"FI", "SE", "DK", "NO", "DE"})
        .select_related("country", "currency")
    )

    assert {link.country.iso2: link.currency.code for link in links} == {
        "FI": "EUR",
        "SE": "SEK",
        "DK": "DKK",
        "NO": "NOK",
        "DE": "EUR",
    }
    assert all(link.source.startswith("https://") for link in links)


@pytest.mark.django_db
def test_reference_seed_exposes_wave_two_current_primary_currencies():
    call_command("seed_reference_data")

    links = (
        CountryCurrency.objects.current(date(2026, 10, 1))
        .primary()
        .filter(country__iso2__in={"JP", "SG", "CA", "NZ"})
        .select_related("country", "currency")
    )

    assert {link.country.iso2: link.currency.code for link in links} == {
        "JP": "JPY",
        "SG": "SGD",
        "CA": "CAD",
        "NZ": "NZD",
    }
    assert all(link.source.startswith("https://") for link in links)


@pytest.mark.django_db
def test_reference_seed_exposes_canonical_region_and_subregion_metadata():
    call_command("seed_reference_data")

    assert {
        country.iso2: (country.region, country.subregion)
        for country in Country.objects.filter(iso2__in={"FI", "JP", "CA", "NZ"}).order_by("iso2")
    } == {
        "CA": ("Americas", "North America"),
        "FI": ("Europe", "Northern Europe"),
        "JP": ("Asia", "Eastern Asia"),
        "NZ": ("Oceania", "Australia and New Zealand"),
    }


@pytest.mark.django_db
def test_reference_seed_adds_first_international_wave_with_official_provenance():
    call_command("seed_reference_data")
    expected = {"GB": "GBP", "CH": "CHF", "AU": "AUD", "PL": "PLN"}
    linked = (
        CountryCurrency.objects.current(date(2026, 10, 10))
        .primary()
        .filter(country__iso2__in=expected)
        .select_related("country", "currency")
    )
    assert {row.country.iso2: row.currency.code for row in linked} == expected
    assert all(row.source.startswith("https://") for row in linked)
    assert all(row.currency.minor_units == 2 for row in linked)
    assert all(row.currency.is_active for row in linked)


@pytest.mark.django_db
def test_international_reference_wave_is_idempotent():
    call_command("seed_reference_data")
    before = {
        (row.country.iso2, row.currency.code, row.source)
        for row in CountryCurrency.objects.filter(
            country__iso2__in={"GB", "CH", "AU", "PL"}
        ).select_related("country", "currency")
    }
    assert len(before) == 4
    call_command("seed_reference_data")
    after = {
        (row.country.iso2, row.currency.code, row.source)
        for row in CountryCurrency.objects.filter(
            country__iso2__in={"GB", "CH", "AU", "PL"}
        ).select_related("country", "currency")
    }
    assert after == before
    assert Currency.objects.filter(code__in={"GBP", "CHF", "AUD", "PLN"}).count() == 4


@pytest.mark.django_db
def test_reference_seed_keeps_the_french_franc_and_euro_eras_separate():
    call_command("seed_reference_data")

    def primary(on):
        return [
            (row.currency.code, row.source)
            for row in CountryCurrency.objects.on_date(on)
            .primary()
            .filter(country__iso2="FR")
            .select_related("currency")
        ]

    source = "https://economy-finance.ec.europa.eu/euro/eu-countries-and-euro/france-and-euro_en"
    assert primary(date(2001, 12, 31)) == [("FRF", source)]
    assert primary(date(2002, 1, 1)) == [("EUR", source)]
    franc = Currency.objects.get(code="FRF")
    assert franc.is_active is False
    assert franc.active_to == date(2001, 12, 31)
