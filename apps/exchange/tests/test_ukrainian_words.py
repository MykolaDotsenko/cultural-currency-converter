from __future__ import annotations

import pytest
from django.core.management import call_command
from django.utils import translation

from apps.common.country_text import in_place, local_name, of_place
from apps.countries.models import City, Country, Currency
from apps.exchange.ask import About, read_question
from apps.exchange.forms import phrase_reference_data
from apps.exchange.management.commands.evaluate_ask import CURRENCY_OF
from apps.exchange.quick_phrase import (
    QuickPhraseUnclear,
    build_phrase_vocabulary,
    interpret_quick_phrase,
)
from apps.exchange.ukrainian_words import in_english


@pytest.fixture
def seeded(db):
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)


def _read(question: str):
    return read_question(question, this_year=2026, currency_of=CURRENCY_OF)


@pytest.mark.parametrize(
    ("question", "about", "place", "rest"),
    [
        ("Чи потрібна готівка в Берліні?", About.CASH, "DE:berlin", {}),
        ("Чи потрібна готівка в Мюнхені?", About.CASH, "DE:munich", {}),
        ("Чи потрібна готівка в Гамбурзі?", About.CASH, "DE:hamburg", {}),
        ("Чи потрібна готівка в Единбурзі?", About.CASH, "GB:edinburgh", {}),
        ("Чи потрібна готівка у Манчестері?", About.CASH, "GB:manchester", {}),
        ("Чи потрібна готівка у Лос-Анджелесі?", About.CASH, "US:los-angeles", {}),
        ("Чи потрібна готівка у Сан-Франциско?", About.CASH, "US:san-francisco", {}),
        ("Чи потрібна готівка в Ізмірі?", About.CASH, "TR:izmir", {}),
        ("Чи потрібна готівка у Чіангмаї?", About.CASH, "TH:chiang-mai", {}),
        ("Чи потрібна готівка на Пхукеті?", About.CASH, "TH:phuket", {}),
        ("Чи потрібна готівка в Севільї?", About.CASH, "ES:seville", {}),
        ("Чи потрібна готівка у Нарі?", About.CASH, "JP:nara", {}),
        ("Чи потрібна готівка у Рованіємі?", About.CASH, "FI:rovaniemi", {}),
        ("Чи потрібна готівка у Бергені?", About.CASH, "NO:bergen", {}),
        ("Чи потрібна готівка у Канкуні?", About.CASH, "MX:cancun", {}),
        ("Чи можна платити карткою в Німеччині?", About.CASH, "DE", {}),
        ("Чи приймають євро в Польщі?", About.CURRENCY, "PL", {}),
        ("Скільки чайових залишати в Нью-Йорку?", About.TIPPING, "US:new-york", {}),
        ("Де зняти готівку в Бангкоку?", About.MACHINES, "TH:bangkok", {}),
        ("Скільки коштує кава в Токіо?", About.PRICE, "JP:tokyo", {"item": "coffee"}),
        ("Скільки коштує таксі у Варшаві?", About.PRICE, "PL:warsaw", {"item": "taxi"}),
        ("Коли наступне свято в Іспанії?", About.HOLIDAYS, "ES", {}),
        ("Чи працюють магазини в неділю в Берліні?", About.HOLIDAYS, "DE:berlin", {}),
        ("Яка валюта в Чехії?", About.CURRENCY, "CZ", {}),
        ("Скільки коштує день у Лісабоні?", About.DAY, "PT:lisbon", {}),
        (
            "Чи вистачить 400 євро на 3 дні в Кракові?",
            About.ENOUGH,
            "PL:krakow",
            {"amount": 400, "currency": "EUR", "days": 3},
        ),
        (
            "Чи вистачить 1000 € на двох на тиждень в Італії?",
            About.ENOUGH,
            "IT",
            {"amount": 1000, "days": 7, "people": 2},
        ),
        (
            "500 крон за обід у Празі — це нормально?",
            About.USUAL,
            "CZ:prague",
            {"amount": 500, "currency": "CZK", "item": "meal"},
        ),
        (
            "5 тис. єн — це багато для Токіо?",
            About.USUAL,
            "JP:tokyo",
            {"amount": 5000, "currency": "JPY"},
        ),
        ("Чому єна так називається?", About.STORY, "JP", {}),
        ("Що можна було купити за 100 єн у 1985 році?", About.PAST, "JP", {"year": 1985}),
        ("Де найдорожча кава?", About.DEARER, "", {"item": "coffee"}),
        ("Скільки буде 300 гривень у злотих?", About.RATE, "", {"into": "PLN"}),
        ("Який курс долара до гривні?", About.RATE, "", {"into": "UAH"}),
        ("Скільки коштує таксі в Ніцці?", About.PRICE, "FR:nice", {"item": "taxi"}),
        ("Скільки коштує квиток у музей в Ліоні?", About.PRICE, "FR:lyon", {"item": "museum"}),
        ("Чи потрібна готівка в Одесі?", About.CASH, "UA:odesa", {}),
        # Never answered here, in any language.
        ("Чи безпечно в Мексиці?", About.SAFETY, "MX", {}),
        ("Чи потрібна віза до Японії?", About.LAW, "JP", {}),
        ("Чи можна пити воду з-під крана в Індії?", About.HEALTH, "IN", {}),
        ("Чи варто зараз купувати долари?", About.INVESTMENT, "", {}),
    ],
)
def test_a_ukrainian_question_is_read_by_the_same_rules(question, about, place, rest):
    read = _read(question)

    assert (read.about, read.place) == (about, place), in_english(question)
    for name, value in rest.items():
        assert getattr(read, name) == value, name


def test_english_text_is_left_alone():
    assert in_english("Do I need cash in Berlin?") == "Do I need cash in Berlin?"


@pytest.mark.django_db
def test_every_place_and_currency_is_understood_in_the_forms_we_print(seeded):
    missed = []
    with translation.override("uk"):
        places = [(country.name, country.iso2) for country in Country.objects.all()]
        places += [
            (city.name, f"{city.country.iso2}:{city.slug}")
            for city in City.objects.select_related("country")
        ]
        for name, token in places:
            for form in (local_name(name), in_place(name), of_place(name)):
                read = _read(f"Яка валюта: {form}?").place
                if read != token and read.partition(":")[0] != token:
                    missed.append((form, in_english(form)))
        for currency in Currency.objects.with_guide():
            name = local_name(currency.name)
            code = _read(f"5 {name}").currency
            if code != currency.code:
                missed.append((name, in_english(name)))
    assert not missed


@pytest.fixture
def vocabulary(seeded):
    currencies, places, _minor_units = phrase_reference_data()
    return build_phrase_vocabulary(currencies, places)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("phrase", "source", "destination", "city"),
    [
        ("100 євро в Токіо", "EUR", "JPY", "tokyo"),
        ("скільки буде 20 євро в єнах", "EUR", "JPY", ""),
        ("5000 єн", "JPY", "EUR", ""),
        ("100 євро до Японії", "EUR", "JPY", ""),
    ],
)
def test_a_ukrainian_phrase_converts(vocabulary, phrase, source, destination, city):
    read = interpret_quick_phrase(phrase, vocabulary, home_currency="EUR")

    assert (read.source_currency, read.destination_currency) == (source, destination)
    assert read.destination_city_slug == city


@pytest.mark.django_db
def test_an_unknown_ukrainian_word_is_named_as_it_was_typed(vocabulary):
    with pytest.raises(QuickPhraseUnclear, match="тугрики"):
        interpret_quick_phrase("100 тугрики в євро", vocabulary, home_currency="EUR")
