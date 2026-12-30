"""The converter for a person who chooses two currencies and no countries."""

import re
from datetime import timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone, translation

from apps.common.country_text import local_name
from apps.countries.currency_list import currency_places, new_currencies
from apps.countries.models import Currency
from apps.exchange.forms import BY_COUNTRY, BY_CURRENCY, CurrentConversionForm
from apps.exchange.last_rates import LastRateStore
from apps.exchange.queries import search_money
from apps.exchange.tests.test_last_rates import _empty_cache, _quote  # noqa: F401
from apps.exchange.tests.test_live_rate import _text, service  # noqa: F401
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401
from apps.exchange.web.by_currency import (
    RECENT_COOKIE,
    RECENT_PLACES_COOKIE,
    country_behind,
    official_rate_caution,
    round_sums,
)
from apps.exchange.web.remembered import LAST_PAIR_COOKIE

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_seeded", "_assets", "service")]

MONEY = {
    "amount": "100",
    "rate_mode": "latest",
    "source_currency": "EUR",
    "destination_currency": "JPY",
    "choose": BY_CURRENCY,
}
COUNTRIES = MONEY | {"source_country": "DE", "destination_country": "JP", "choose": BY_COUNTRY}


@pytest.fixture
def _seeded(db):
    call_command("seed_reference_data", verbosity=0)


def _keep(base="EUR", quote="JPY", rate="175"):
    LastRateStore().keep([_quote(base, quote, rate, now=timezone.now() - timedelta(hours=1))])


def _press(client, action, data):
    return client.post(reverse("converter"), data | {"action": action}, HTTP_HX_REQUEST="true")


def test_two_currencies_without_a_country_are_money_alone():
    alone = CurrentConversionForm(MONEY)
    assert alone.is_valid(), alone.errors
    assert alone.by_currency

    asked_before = {key: value for key, value in MONEY.items() if key != "choose"}
    assert CurrentConversionForm(asked_before).by_currency
    assert not CurrentConversionForm(COUNTRIES).by_currency


def test_money_without_a_guide_can_be_converted():
    form = CurrentConversionForm(MONEY | {"destination_currency": "HUF"})
    assert form.is_valid(), form.errors


def test_the_switch_forgets_no_sum_and_finds_the_way_back(client):
    _keep()
    there = _press(client, "by-currency", COUNTRIES)
    form = there.context["form"]
    assert form.by_currency and form["places"].value() == "DE-JP"
    assert form["amount"].value() == "100"
    assert "qa-landmark-cover" not in _text(there)

    back = _press(client, "by-country", MONEY | {"places": "DE-JP"}).context["form"]
    assert not back.by_currency
    assert (back["source_country"].value(), back["destination_country"].value()) == ("DE", "JP")
    assert back["amount"].value() == "100"


@pytest.mark.parametrize(
    ("money", "places", "country"),
    [("EUR", "DE-JP", "DE"), ("EUR", "", "FI"), ("EUR", "US-JP", "FI"), ("HUF", "DE-JP", "")],
)
def test_the_way_back_leads_to_a_country_with_that_money(money, places, country):
    assert country_behind(money, places) == country


def test_what_it_buys_opens_the_prices_for_the_same_sum(client, service):  # noqa: F811
    _keep()
    page = _press(client, "what-it-buys", MONEY)

    assert not page.context["form"].by_currency
    assert "conversion-result" in page.content.decode()
    assert page.context["form"]["destination_country"].value() == "JP"


def test_the_answer_brings_round_sums_and_the_way_to_the_prices(client):
    _keep()
    text = _text(client.get(reverse("live_rate"), MONEY, HTTP_HX_REQUEST="true"))

    assert "1000 EUR" in text and "175\u00a0000 JPY" in text
    assert 'value="what-it-buys"' in text
    # With countries the prices are on the page already.
    assert "qa-round-sums" not in _text(
        client.get(reverse("live_rate"), COUNTRIES, HTTP_HX_REQUEST="true")
    )


def test_money_without_a_guide_promises_no_prices(client):
    _keep("EUR", "HUF", "390")
    asked = MONEY | {"destination_currency": "HUF"}
    text = _text(client.get(reverse("live_rate"), asked, HTTP_HX_REQUEST="true"))

    assert "39\u00a0000" in text and "qa-round-sums" in text
    assert "what-it-buys" not in text


def test_round_sums_grow_with_small_money():
    quote = _quote("JPY", "EUR", "0.0057", now=timezone.now())
    rows = round_sums(quote, Currency.objects.get(code="EUR"), Decimal(100))

    assert rows[0] == ("100 JPY", "0.57 EUR")
    assert rows[-1] == ("100\u00a0000 JPY", "570.00 EUR")


def test_an_official_rate_that_nobody_gets_says_so():
    assert "IRR" in official_rate_caution("EUR", "IRR")
    assert official_rate_caution("EUR", "HUF") == ""


def test_the_next_visit_opens_the_same_way(client):
    _keep()
    client.get(reverse("live_rate"), MONEY, HTTP_HX_REQUEST="true")
    assert client.cookies[RECENT_COOKIE].value == "EUR-JPY"
    assert LAST_PAIR_COOKIE in client.cookies

    form = client.get(reverse("converter")).context["form"]
    assert form.by_currency
    assert (form["source_currency"].value(), form["destination_currency"].value()) == ("EUR", "JPY")


def test_a_new_person_starts_with_countries(client):
    assert not client.get(reverse("converter")).context["form"].by_currency


@pytest.mark.parametrize("value", ["", "EUR", "<b>-???", "XXX-YYY-ZZZ", "eur-" * 40])
def test_a_spoiled_list_of_recent_money_changes_nothing(client, value):
    client.cookies[RECENT_COOKIE] = value
    page = client.get(
        reverse("picker_options"),
        {"side": "source", "choose": BY_CURRENCY, "source_currency": "EUR"},
        HTTP_HX_REQUEST="true",
    )
    assert page.status_code == 200
    assert "<b>-" not in page.content.decode()


def _found(query, **more):
    return [option.code for option in search_money(query=query, past=False, **more).others]


@pytest.mark.parametrize(
    ("query", "first"),
    [("huf", "HUF"), ("Hungary", "HUF"), ("forint", "HUF"), ("dollar", "USD"), ("Iran", "IRR")],
)
def test_money_is_found_by_code_name_and_country(query, first):
    assert _found(query)[0] == first


def test_money_is_found_in_ukrainian_and_by_latin_letters():
    with translation.override("uk"):
        assert _found("Угорщина")[0] == "HUF"
        assert _found("hungary")[0] == "HUF"
        assert _found("юань") == ["CNY"]


def test_without_a_search_each_currency_stands_in_one_group():
    groups = search_money(query="", past=False, recent=("HUF", "USD", "QQQ"))

    assert [option.code for option in groups.recent] == ["HUF", "USD"]
    assert "USD" not in [option.code for option in groups.often]
    codes = [option.code for option in (*groups.recent, *groups.often, *groups.others)]
    assert len(codes) == len(set(codes)) == Currency.objects.filter(is_active=True).count()


def _said(client, phrase, prefix=""):
    response = client.post(f"{prefix}{reverse('quick_phrase')}", {"phrase": phrase})
    if response.status_code != 303:
        return response.context["phrase_message"]
    query = parse_qs(urlsplit(response["Location"]).query)
    return query["source_currency"][0], query["destination_currency"][0], query["amount"][0]


@pytest.mark.parametrize(
    ("phrase", "answer"),
    [
        ("100 euros in forints", ("EUR", "HUF", "100")),
        ("100 euros in Hungary", ("EUR", "HUF", "100")),
        ("5000 HUF in euros", ("HUF", "EUR", "5000")),
        ("100 EUR to ALL", ("EUR", "ALL", "100")),
        ("100 euros in Israeli shekels", ("EUR", "ILS", "100")),
        # What a word meant before the long list came, it still means.
        ("100 euros in pesos", ("EUR", "MXN", "100")),
    ],
)
def test_a_phrase_may_name_money_without_a_guide(client, phrase, answer):
    assert _said(client, phrase) == answer


def test_a_phrase_with_an_unclear_name_gets_a_question(client):
    assert _said(client, "100 euros in dinars") == "Which dinars do you mean?"
    # Most people mean the Russian ones, and we have no rate for those.
    assert "rubles" in _said(client, "100 euros in rubles")


@pytest.mark.parametrize(
    ("phrase", "answer"),
    [
        ("100 євро у форинтах", ("EUR", "HUF", "100")),  # noqa: RUF001
        ("5000 єн у чилійських песо", ("JPY", "CLP", "5000")),  # noqa: RUF001
        ("100 євро в Лаосі", ("EUR", "LAK", "100")),
        ("200 злотих у тенге", ("PLN", "KZT", "200")),  # noqa: RUF001
        ("100 білоруських рублів у гривні", ("BYN", "UAH", "100")),  # noqa: RUF001
    ],
)
def test_a_ukrainian_phrase_may_name_it_in_any_form(client, phrase, answer):
    with translation.override("uk"):
        assert _said(client, phrase) == answer


@pytest.mark.parametrize("phrase", ["Do I need cash in Hungary?", "100 dollars for a week in Laos"])
def test_a_question_about_the_place_is_still_a_question(client, phrase):
    response = client.post(reverse("quick_phrase"), {"phrase": phrase})
    assert "source_currency" not in response.headers.get("Location", "")


def test_every_new_name_is_read_the_way_we_print_it(client):
    missed = []
    with translation.override("uk"):
        for money in new_currencies():
            names = (local_name(money.name), currency_places("uk")[money.code][0])
            missed += [
                name
                for name in names
                if _said(client, f"100 євро в {name}") != ("EUR", money.code, "100")
            ]
    assert missed == []


def _options(page):
    return re.findall(
        r'data-country-code="(\w*)"[^>]*?data-currency-code="(\w+)"', page.content.decode()
    )


def test_countries_used_last_stand_first_and_once(client):
    client.cookies[RECENT_PLACES_COOKIE] = "SE-XX-FI-SE"
    page = client.get(
        reverse("picker_options"),
        {"side": "source", "source_country": "FI", "source_currency": "EUR"},
        HTTP_HX_REQUEST="true",
    )
    options = _options(page)

    assert options[0] == ("FI", "EUR")
    assert 'aria-current="true"' in page.content.decode()
    assert len(options) == len(set(options))
    # Money without a country is found by a search and behind "Currencies".
    assert all(country for country, _currency in options)


def test_an_answer_puts_its_countries_on_top_of_the_list(client):
    _keep()
    client.get(reverse("live_rate"), COUNTRIES, HTTP_HX_REQUEST="true")
    assert client.cookies[RECENT_PLACES_COOKIE].value == "DE-JP"
