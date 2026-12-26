"""The money without a guide: what the file holds and what the seed command makes of it."""

import pytest
from django.core.management import call_command
from django.utils import translation

from apps.common.country_text import local_name
from apps.countries.currency_list import (
    OFFICIAL_RATE_DIFFERS,
    OFTEN_CHOSEN,
    currency_of_place,
    currency_places,
    new_currencies,
)
from apps.countries.models import Currency


@pytest.fixture
def seeded(db):
    call_command("seed_reference_data", verbosity=0)


def test_the_list_holds_ordinary_money_only():
    codes = [currency.code for currency in new_currencies()]

    assert len(codes) == len(set(codes)) > 100
    # Metals, a unit of account, and money that is nobody's national currency.
    assert not {"XAU", "XAG", "XPT", "XPD", "XDR", "BTC", "CNH", "CMD"} & set(codes)
    assert set(codes) >= OFFICIAL_RATE_DIFFERS
    for currency in new_currencies():
        assert currency.minor_units in {0, 2, 3}, currency.code
        assert currency.name.strip() and len(currency.symbol) <= 8, currency.code


def test_every_currency_is_found_by_the_places_that_use_it():
    for language in ("en", "uk"):
        places = currency_places(language)
        for code, names in places.items():
            assert names and len(names) == len(set(names)), (language, code)
            assert not any(sign in name for name in names for sign in "&()"), (language, code)
    assert currency_of_place()["Hungary"] == "HUF"
    assert currency_of_place()["Hong Kong"] == "HKD"


@pytest.mark.django_db
def test_the_seed_brings_the_new_money_and_leaves_the_guides_alone(seeded):
    active = set(Currency.objects.filter(is_active=True).values_list("code", flat=True))
    guide = set(Currency.objects.with_guide().values_list("code", flat=True))
    new = {currency.code for currency in new_currencies()}

    assert new | guide == active and not new & guide
    assert set(OFTEN_CHOSEN) <= guide
    assert Currency.objects.get(code="KWD").minor_units == 3

    call_command("seed_reference_data", verbosity=0)
    assert Currency.objects.filter(is_active=True).count() == len(active)


def test_every_new_name_is_translated():
    with translation.override("uk"):
        left = [money.name for money in new_currencies() if local_name(money.name) == money.name]
    assert left == []
