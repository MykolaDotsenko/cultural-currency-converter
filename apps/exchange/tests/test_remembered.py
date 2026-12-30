"""What was asked last opens the next page: the person's money and place, and for now the sum."""

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse

from apps.accounts.models import AccountPreferences
from apps.countries.models import Currency
from apps.exchange.tests.test_last_rates import _empty_cache  # noqa: F401
from apps.exchange.tests.test_live_rate import service  # noqa: F401
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401
from apps.exchange.web.remembered import LAST_PAIR_COOKIE, VISIT_COOKIE

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_seeded", "_assets", "service")]

OWN_PAGE = {"Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def _seeded():
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)


def _type(client, amount, **changes):
    asked = {
        "amount": amount,
        "source_currency": "UAH",
        "source_country": "UA",
        "destination_currency": "JPY",
        "destination_country": "JP",
    }
    return client.get(reverse("live_rate"), asked | changes, HTTP_HX_REQUEST="true")


def _opens_with(client, name, *fields, **query):
    form = client.get(reverse(name), query).context["form"]
    return tuple(str(form[field].value() or "") for field in fields)


def test_every_tool_opens_with_the_sum_the_money_and_the_place(client):
    cookie = _type(client, "5 000").cookies[VISIT_COOKIE]

    assert cookie.value == "5000_UAH_JP"
    assert VISIT_COOKIE in client.get(reverse("privacy")).content.decode()
    assert (cookie["httponly"], cookie["samesite"], cookie["max-age"]) == (True, "Lax", 7200)

    assert _opens_with(client, "converter", "amount", "source_currency") == ("5000", "UAH")
    plan = _opens_with(client, "destination_mode", "amount", "source_currency", "destination")
    assert plan == ("5000", "UAH", "JP")
    compared = ("amount", "source_currency", "left_destination", "right_destination")
    assert _opens_with(client, "destination_comparison", *compared) == ("5000", "UAH", "JP", "")
    assert _opens_with(client, "price_check", "amount", "home", "there") == ("", "UAH", "JP:tokyo")
    assert _opens_with(client, "is_it_enough", "amount", "currency", "there") == (
        "5000",
        "UAH",
        "JP:tokyo",
    )
    assert _opens_with(client, "same_amount_destinations", "amount", "source_currency") == (
        "5000",
        "UAH",
    )
    assert _opens_with(client, "usual_day", "home", "there") == ("UA:kyiv", "JP:tokyo")
    assert _opens_with(client, "money_feel", "home", "there") == ("UA:kyiv", "JP:tokyo")
    assert _opens_with(client, "where_further", "home", "amount") == ("UA:kyiv", "5000")
    assert _opens_with(client, "wallet", "home", "there") == ("UAH", "JPY")
    assert _opens_with(client, "bill", "home", "country") == ("UAH", "JP")
    assert _opens_with(client, "shopping_calculation", "home_currency", "item_price") == (
        "UAH",
        "100",
    )
    assert _opens_with(client, "time_machine", "country") == ("UA",)


def test_a_first_visit_is_what_it_was(client):
    # The page asks for the rate it opened with, and nobody has chosen anything.
    response = _type(client, "100", source_currency="EUR", source_country="FI")

    assert not {VISIT_COOKIE, LAST_PAIR_COOKIE} & set(response.cookies)
    compared = ("amount", "source_currency", "left_destination")
    assert _opens_with(client, "destination_comparison", *compared) == ("500", "EUR", "")
    assert _opens_with(client, "is_it_enough", "amount", "there") == ("500", "JP:tokyo")
    assert _opens_with(client, "bill", "home", "country") == ("EUR", "US")


def test_the_sum_a_page_opens_with_is_not_a_sum_somebody_typed(client):
    assert _type(client, "100").cookies[VISIT_COOKIE].value == "_UAH_JP"
    # So a comparison of whole trips keeps its own larger example.
    assert _opens_with(client, "destination_comparison", "amount") == ("500",)

    _type(client, "750")
    assert _type(client, "100").cookies[VISIT_COOKIE].value == "100_UAH_JP"


def test_a_sum_never_changes_its_money(client):
    _type(client, "750")

    assert _opens_with(
        client, "destination_comparison", "amount", "source_currency", source_currency="EUR"
    ) == ("500", "EUR")
    assert _opens_with(
        client, "destination_mode", "amount", "source_currency", source_currency="EUR"
    ) == ("100", "EUR")
    assert _opens_with(client, "is_it_enough", "amount", currency="EUR") == ("500",)


def test_an_address_says_more_than_the_memory(client):
    _type(client, "750")

    named = {"amount": "40", "currency": "GBP", "there": "PL:warsaw"}
    assert _opens_with(client, "is_it_enough", *named, **named) == ("40", "GBP", "PL:warsaw")
    assert _opens_with(client, "destination_mode", "destination", destination="GB") == ("GB",)
    assert _opens_with(client, "price_check", "there", "home", there="GB:london", home="USD") == (
        "GB:london",
        "USD",
    )


def test_a_question_asked_in_a_tool_is_carried_but_does_not_move_the_converter(client):
    euros_to_pounds = {"source_currency": "EUR", "source_country": "FI"} | {
        "destination_currency": "GBP",
        "destination_country": "GB",
    }
    _type(client, "750", **euros_to_pounds)
    asked = {"amount": "9000", "currency": "UAH", "there": "PL:krakow"}
    response = client.get(reverse("is_it_enough"), asked, headers=OWN_PAGE)

    assert response.cookies[VISIT_COOKIE].value == "9000_UAH_PL:krakow"
    assert _opens_with(client, "price_check", "home", "there") == ("UAH", "PL:krakow")
    assert _opens_with(client, "wallet", "home", "there") == ("UAH", "PLN")
    pair = _opens_with(client, "converter", "source_currency", "destination_currency", "amount")
    assert pair == ("EUR", "GBP", "100")


def test_a_link_from_a_friend_leaves_the_memory_alone(client):
    asked = {"amount": "9000", "currency": "GBP", "there": "PL:krakow"}
    conversion = {
        "convert": "1",
        "amount": "5000",
        "source_currency": "UAH",
        "source_country": "UA",
        "destination_currency": "JPY",
        "destination_country": "JP",
    }

    for headers in ({}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "none"}):
        response = client.get(reverse("is_it_enough"), asked, headers=headers)
        assert VISIT_COOKIE not in response.cookies
        response = client.get(reverse("converter"), conversion, headers=headers)
        assert response.context["result_component"]
        assert not {VISIT_COOKIE, LAST_PAIR_COOKIE} & set(response.cookies)

    response = client.get(reverse("converter"), conversion, headers=OWN_PAGE)
    assert response.cookies[LAST_PAIR_COOKIE].value == "UAH-UA-JPY-JP"


def test_a_comparison_is_carried_too(client):
    response = client.post(
        reverse("destination_comparison"),
        {
            "amount": "800",
            "source_currency": "GBP",
            "left_destination": "PL:warsaw",
            "right_destination": "JP:tokyo",
            "duration_days": "3",
            "travelers": "1",
            "units_coffee": "1",
        },
    )

    assert response.status_code == 200
    assert response.cookies[VISIT_COOKIE].value == "800_GBP_PL:warsaw"


def test_the_chosen_city_stays_while_its_country_does(client):
    _type(client, "750", destination_city_slug="kyoto")
    assert _type(client, "800").cookies[VISIT_COOKIE].value == "800_UAH_JP:kyoto"
    changed = _type(client, "800", destination_currency="GBP", destination_country="GB")
    assert changed.cookies[VISIT_COOKIE].value == "800_UAH_GB"


def test_money_chosen_without_a_country_finds_its_place(client):
    _type(client, "750", source_country="", destination_country="")

    assert _opens_with(client, "usual_day", "home", "there") == ("UA:kyiv", "JP:tokyo")
    assert _opens_with(client, "wallet", "home", "there") == ("UAH", "JPY")
    assert _opens_with(client, "destination_mode", "destination", "source_currency") == ("", "UAH")


def test_somebody_who_asks_in_yen_is_not_sent_to_japan(client):
    asked = {"amount": "9000", "currency": "JPY", "there": "PL:krakow"}
    client.get(reverse("is_it_enough"), asked, headers=OWN_PAGE)

    pair = _opens_with(client, "converter", "source_currency", "destination_currency", "amount")
    assert pair == ("JPY", "EUR", "9000")


def test_a_narrow_list_of_money_starts_with_the_code(client):
    for name, field in (("is_it_enough", "currency"), ("price_check", "home")):
        choices = client.get(reverse(name)).context["form"].fields[field].choices
        assert all(label.startswith(f"{code} \u00b7 ") for code, label in choices), name


def test_home_is_never_the_place_to_go_as_well(client):
    _type(client, "750", destination_currency="UAH", destination_country="UA")

    home, there = _opens_with(client, "usual_day", "home", "there")
    assert home == "UA:kyiv" != there
    home, there = _opens_with(client, "wallet", "home", "there")
    assert home == "UAH" != there


def test_the_account_speaks_before_an_old_pair_and_after_this_visit(client):
    user = get_user_model().objects.create_user("traveller")
    AccountPreferences.objects.create(user=user, home_currency=Currency.objects.get(code="GBP"))
    client.force_login(user)
    client.cookies[LAST_PAIR_COOKIE] = "UAH-UA-JPY-JP"
    assert _opens_with(client, "price_check", "home") == ("GBP",)

    _type(client, "750")
    assert _opens_with(client, "price_check", "home") == ("UAH",)


_TOOLS = (
    "converter",
    "destination_mode",
    "destination_comparison",
    "price_check",
    "is_it_enough",
    "same_amount_destinations",
    "usual_day",
    "money_feel",
    "where_further",
    "wallet",
    "bill",
    "shopping_calculation",
    "time_machine",
)


def test_a_spoiled_cookie_changes_nothing(client):
    client.cookies[LAST_PAIR_COOKIE] = "AAA-ZZ-BBB-YY"
    client.cookies[VISIT_COOKIE] = "5_AAA_ZZ:nowhere"
    for name in _TOOLS:
        assert client.get(reverse(name)).status_code == 200, name

    spoiled = ("x", "__", "1e9_UAH_JP", "-5_UAH_JP", "5_UAH_JP:../..", "<b>_EUR_JP", "750_FIM_JP")
    for value in (*spoiled, f"{'9' * 16}_UAH_JP"):
        client.cookies[VISIT_COOKIE] = value
        opened = _opens_with(client, "is_it_enough", "amount", "currency")
        assert opened == ("500", "EUR"), value


def test_a_sum_that_cannot_be_read_is_not_carried(client):
    for amount in ("", "0", "abc", "12.345678", "-3"):
        assert _type(client, amount).cookies[VISIT_COOKIE].value == "_UAH_JP", amount


def test_the_past_does_not_touch_the_sum_of_today(client):
    _type(client, "750")
    asked = {
        "amount": "20",
        "source_currency": "UAH",
        "source_country": "UA",
        "destination_currency": "JPY",
        "destination_country": "JP",
        "year": "2020",
    }
    client.get(reverse("historical_rates_table"), asked, HTTP_HX_REQUEST="true")

    assert client.cookies[VISIT_COOKIE].value == "750_UAH_JP"
