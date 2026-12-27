# ruff: noqa: RUF001
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.exchange.quick_phrase import (
    PhraseCurrency,
    PhrasePlace,
    QuickPhraseUnclear,
    build_phrase_vocabulary,
    interpret_quick_phrase,
)

CURRENCIES = (
    PhraseCurrency("CAD", "Canadian dollar", "$"),
    PhraseCurrency("DKK", "Danish krone", "kr"),
    PhraseCurrency("EUR", "Euro", "€"),
    PhraseCurrency("GBP", "Pound sterling", "£"),
    PhraseCurrency("JPY", "Japanese yen", "¥"),
    PhraseCurrency("NOK", "Norwegian krone", "kr"),
    PhraseCurrency("PLN", "Polish złoty", "zł"),
    PhraseCurrency("SEK", "Swedish krona", "kr"),
    PhraseCurrency("SGD", "Singapore dollar", "S$"),
    PhraseCurrency("USD", "US dollar", "$"),
)
PLACES = (
    PhrasePlace("CH", "Zürich", "CAD", "zurich"),
    PhrasePlace("DK", "Copenhagen", "DKK", "copenhagen"),
    PhrasePlace("JP", "Japan", "JPY"),
    PhrasePlace("JP", "Tokyo", "JPY", "tokyo"),
    PhrasePlace("NO", "Norway", "NOK"),
    PhrasePlace("PL", "Poland", "PLN"),
    PhrasePlace("SE", "Sweden", "SEK"),
    PhrasePlace("SG", "Singapore", "SGD"),
    PhrasePlace("SG", "Singapore", "SGD", "singapore"),
    PhrasePlace("US", "United States", "USD"),
)
VOCABULARY = build_phrase_vocabulary(CURRENCIES, PLACES)


def _interpret(phrase: str):
    return interpret_quick_phrase(phrase, VOCABULARY, home_currency="EUR")


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("100 euros in Tokyo", ("100", "EUR", "JPY", "", "JP", "tokyo")),
        ("€100 to yen", ("100", "EUR", "JPY", "", "", "")),
        ("How much is 5000 yen in euros?", ("5000", "JPY", "EUR", "", "", "")),
        # A price seen abroad is answered in money at home.
        ("5000 yen in Tokyo", ("5000", "JPY", "EUR", "JP", "", "")),
        ("5000¥", ("5000", "JPY", "EUR", "", "", "")),
        ("250 kr from Sweden to Poland", ("250", "SEK", "PLN", "SE", "PL", "")),
        ("US$50 to CAD", ("50", "USD", "CAD", "", "", "")),
        ("S$50 to yen", ("50", "SGD", "JPY", "", "", "")),
        ("£20 in Singapore", ("20", "GBP", "SGD", "", "SG", "singapore")),
        ("100 zł to euros", ("100", "PLN", "EUR", "", "", "")),
        ("100 in Zurich", ("100", "EUR", "CAD", "", "CH", "zurich")),
        ("ten thousand yen in euros", ("10000", "JPY", "EUR", "", "", "")),
        ("2.5k usd to eur", ("2500", "USD", "EUR", "", "", "")),
        ("thirty-five pounds", ("35", "GBP", "EUR", "", "", "")),
        # In Ukrainian a dollar without a country is the American one.
        ("50 доларів", ("50", "USD", "EUR", "", "", "")),
        ("10 тисяч єн", ("10000", "JPY", "EUR", "", "", "")),
        ("двадцять п’ять фунтів у єнах", ("25", "GBP", "JPY", "", "", "")),
        ("1,000.50 usd to eur", ("1,000.50", "USD", "EUR", "", "", "")),
        ("1 500,50 euros in Norway", ("1 500,50", "EUR", "NOK", "", "NO", "")),
    ],
)
def test_phrase_becomes_one_canonical_conversion(phrase, expected):
    result = _interpret(phrase)

    assert (
        result.amount_text,
        result.source_currency,
        result.destination_currency,
        result.source_country,
        result.destination_country,
        result.destination_city_slug,
    ) == expected


@pytest.mark.parametrize(
    ("phrase", "question"),
    [
        ("Tokyo", "How much?"),
        ("100 euros for 3 days in Tokyo", "one amount"),
        ("100 euros", "Where to?"),
        ("100 euros in Japan or Norway", "Name one place"),
        ("100 yen to euros in Norway", "does not use"),
        ("100 euros to euros", "same currency"),
        # Unknown words are never dropped: the source would silently become the home currency.
        ("100 pesos to yen", "“pesos”"),
        ("100 euros in London", "“london”"),
        # The Canadian price may be meant, so nobody chooses for the person.
        ("100 доларів у Цюриху", "Which money"),
        # Our own English word for what was typed is never shown back.
        ("100 євро на таксі в Токіо", "We did not understand"),
    ],
)
def test_unclear_phrase_asks_instead_of_guessing(phrase, question):
    with pytest.raises(QuickPhraseUnclear) as unclear:
        _interpret(phrase)

    assert question in unclear.value.message


def test_shared_currency_name_offers_answers_that_work():
    with pytest.raises(QuickPhraseUnclear) as unclear:
        _interpret("$50 in Tokyo")

    choices = unclear.value.choices
    assert [choice.label for choice in choices] == [
        "US dollar",
        "Canadian dollar",
        "Singapore dollar",
    ]
    assert [_interpret(choice.phrase).source_currency for choice in choices] == [
        "USD",
        "CAD",
        "SGD",
    ]


@pytest.mark.django_db
class TestQuickPhraseView:
    @pytest.fixture(autouse=True)
    def reference_data(self, settings):
        settings.VITE_DEV_SERVER_ENABLED = True
        call_command("seed_reference_data", verbosity=0)
        call_command("seed_destination_context", verbosity=0)

    def test_home_offers_the_phrase_field(self, client):
        response = client.get(reverse("converter"))

        assert f'action="{reverse("quick_phrase")}"' in response.content.decode()

    def test_phrase_redirects_to_the_canonical_converter(self, client):
        response = client.post(reverse("quick_phrase"), {"phrase": "100 euros in Tokyo"})

        assert response.status_code == 303
        target = urlsplit(response["Location"])
        assert target.path == reverse("converter")
        assert parse_qs(target.query) == {
            "convert": ["1"],
            "amount": ["100"],
            "source_country": ["FI"],
            "source_currency": ["EUR"],
            "destination_country": ["JP"],
            "destination_currency": ["JPY"],
            "destination_city_slug": ["tokyo"],
        }

    def test_unclear_phrase_keeps_the_text_and_offers_choices(self, client):
        response = client.post(reverse("quick_phrase"), {"phrase": "50 dollars to yen"})

        body = response.content.decode()
        assert response.status_code == 422
        assert "Which dollars do you mean?" in body
        assert 'value="50 dollars to yen"' in body
        assert 'name="phrase" value="50 USD to yen"' in body
        assert "no-store" in response["Cache-Control"]

    @pytest.mark.parametrize(
        ("phrase", "money"),
        [
            ("a million lira in 1995", ""),
            ("100 pesos in 1985", ""),
            ("a million lira in 2010", "money=TRY"),
            ("100 pounds in 1975", "money=GBP"),
        ],
    )
    def test_a_sum_of_long_ago_is_in_the_money_of_that_year(self, client, phrase, money):
        """New lira and new pesos came later and took six and three zeros off."""

        response = client.post(reverse("quick_phrase"), {"phrase": phrase})

        assert response.status_code == 303
        assert ("money=" in response["Location"]) is bool(money)
        assert money in response["Location"]

    @pytest.mark.parametrize(
        ("phrase", "word"),
        [("курс йены", "йены"), ("доллар евро", "доллар"), ("rate of the wampum", "wampum")],
    )
    def test_an_unknown_word_is_named_even_without_a_sum(self, client, phrase, word):
        response = client.post(reverse("quick_phrase"), {"phrase": phrase})

        assert response.status_code == 422
        assert f"“{word}”" in response.content.decode()

    @pytest.mark.parametrize(
        ("phrase", "address"),
        [
            ("dollar rate", "/convert/usd/eur/"),
            ("курс долара", "/convert/usd/eur/"),
            ("what was the exchange rate of the euro in 2008", "/rates/?"),
            ("який був курс євро у 2008 році", "/rates/?"),
            ("usd jpy 15 june 1971", "requested_date=1971-06-15"),
            ("курс долара 15.03.2014", "requested_date=2014-03-15"),
            ("dollar rate 2014-03-15", "requested_date=2014-03-15"),
            ("курс долара у березні 2014", "year=2014&month=3"),
            # There was no such day, so the year answers.
            ("dollar rate 29 february 2021", "year=2021"),
            ("100 dollars in 1970", "year=1970&amount=100&money=USD"),
            # Two kinds of money and no sum ask for the rate, and so does one kind alone.
            ("eur pln", "/convert/eur/pln/"),
            ("євро злотий", "/convert/eur/pln/"),
            ("грн до євро", "/convert/uah/eur/"),
            ("yen", "/convert/jpy/eur/"),
            # The year of a month is not a sum of the money named after it.
            ("may 2015 dollars to hryvnia", "amount=1&source_currency=USD"),
            ("курс у травні 2015 долар гривня", "year=2015&month=5"),
            # Naming both sides is a conversion, not a search for a cash machine.
            ("I want to change 200 euros for zloty", "destination_currency=PLN"),
            ("хочу поміняти 200 євро на злоті", "destination_currency=PLN"),
            ("where can I change 200 euros for zloty", "about=machines"),
            ("what is a yen", "/currency/JPY/"),
            ("що таке злотий", "/currency/PLN/"),
            # The sum has no money of its own, so it is in the money of home.
            ("how much is 100 in Spain", "amount=100&source_country=FI"),
            ("скільки буде 100 в іспанії", "amount=100&source_country=FI"),
            ("сума 1500, їду в Лісабон", "amount=1500"),
            ("скільки гривень дадуть за 300 доларів", "source_currency=USD"),
            ("100 kr in Sweden", "source_currency=SEK"),
            ("коли вихідні в Японії", "about=holidays"),
            ("50 dollars a day in Bangkok", "amount=50&currency=USD"),
            # Wages of long ago open the prices of that year.
            ("мама заробляла 200000 злотих у 1985", "/time-machine/?country=PL&year=1985"),
        ],
    )
    def test_a_question_about_the_rate_itself_opens_the_rate(self, client, phrase, address):
        response = client.post(reverse("quick_phrase"), {"phrase": phrase})

        assert response.status_code == 303, response.context["phrase_message"]
        assert address in response["Location"]

    def test_amount_rules_match_the_converter(self, client):
        response = client.post(reverse("quick_phrase"), {"phrase": "1,500 euros in Tokyo"})

        assert response.status_code == 422
        assert b"This amount is ambiguous" in response.content

    def test_phrase_is_escaped_and_bounded(self, client):
        response = client.post(
            reverse("quick_phrase"),
            {"phrase": "<script>alert(1)</script>" + "x" * 200},
        )

        assert response.status_code == 422
        assert b"<script>alert(1)" not in response.content

    def test_page_opens_without_a_phrase(self, client):
        assert client.get(reverse("quick_phrase")).status_code == 200
