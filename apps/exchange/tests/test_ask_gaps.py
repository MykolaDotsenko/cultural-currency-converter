"""What the question page says when it understands a question and has no answer of its own."""

from __future__ import annotations

from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.countries.city_positions import _CITY_CENTRES
from apps.countries.models import Country
from apps.culture.models import PublicHolidayObservation
from apps.exchange.ask_dates import find_days_off, known_date, past_day
from apps.exchange.ask_places import OTHER_PLACE_NAMES, UNLISTED_COUNTRIES, shown_name
from apps.exchange.ask_things import SERVICES, THINGS
from apps.exchange.tests.test_ask import _ask, _no_ai, world  # noqa: F401
from apps.exchange.tests.test_usual_day import _assets, priced_places  # noqa: F401


def _answered(client, question: str):
    response = _ask(client, question)
    assert response.status_code == 303, question
    return response["Location"], client.get(response["Location"])


@pytest.mark.parametrize(
    ("question", "title", "rate"),
    [
        ("How much is a coffee in Vienna?", "Austria is not in our list yet.", ""),
        ("Is 700 euros enough for a week in Montenegro?", "Montenegro is not in our list yet.", ""),
        ("Santorini", "Greece is not in our list yet.", ""),
        (
            "How many forints for 90 euros?",
            "Hungary is not in our list yet.",
            "/?convert=1&amount=90&source_currency=EUR&destination_currency=HUF&choose=currency",
        ),
    ],
)
def test_a_country_we_do_not_have_is_named_and_never_replaced(
    client,
    world,  # noqa: F811
    question,
    title,
    rate,
):
    _, page = _answered(client, question)
    gap = page.context["gap"]

    assert gap.title == title
    # Money that both places share needs no rate.
    assert (gap.link.url if gap.link else "") == rate and gap.rows == ()
    assert "answer" not in page.context


def test_two_places_of_which_one_is_unknown_offer_the_other(client, world):  # noqa: F811
    _, page = _answered(client, "Is Tokyo cheaper than Budapest?")
    assert page.context["gap"].title == "Hungary is not in our list yet."
    assert page.context["gap"].link.url == "/ask/?about=day&place=JP%3Atokyo"


def test_a_city_without_prices_offers_the_nearest_with_the_same_numbers(client, world):  # noqa: F811
    _, page = _answered(client, "Is 300 euros enough for 3 days in Yokohama for two people?")
    gap = page.context["gap"]

    assert gap.title == "Yokohama has no prices here yet."
    assert gap.link.label == "See Tokyo instead"
    assert gap.link.url == ("/enough/?there=JP%3Atokyo&days=3&people=2&amount=300&currency=EUR")


def test_a_thing_without_a_price_shows_what_was_checked_there(client, world):  # noqa: F811
    address, page = _answered(client, "They charged me 1500 yen for a beer in Tokyo, fair?")
    gap = page.context["gap"]

    assert "about=usual" in address and "thing=beer" in address and "amount=1500" in address
    assert gap.title == "Beer in Tokyo: no checked price yet."
    assert ("Meal", "800\u20132000 JPY") in [row[:2] for row in gap.rows]
    for _name, _price, url in gap.rows:
        assert client.get(url).context["answer"].lead


def test_a_named_sum_is_converted_beside_the_gap(client, world):  # noqa: F811
    _, page = _answered(client, "Is 10 euros a lot for a beer in Tokyo?")
    assert "10 EUR is about 1745 JPY." in page.context["gap"].detail


def test_an_unknown_thing_never_becomes_the_price_of_a_day(client, world):  # noqa: F811
    address, page = _answered(client, "How much is a llama ride in Tokyo?")
    assert address == "/ask/?about=price&place=JP%3Atokyo&thing=other"
    assert page.context["gap"].title == "We have no checked price for that yet."
    assert "llama" not in page.content.decode()


def test_a_wider_answer_says_that_it_is_wider(client, world):  # noqa: F811
    _, page = _answered(client, "Do I need cash in Yokohama?")
    answer = page.context["answer"]

    assert answer.lead == "Carry a little cash."
    assert answer.caveat == "Yokohama has no guide here yet, so this is about Japan."
    assert answer.caveat in page.content.decode()


def test_a_bank_we_did_not_check_is_named(client, world):  # noqa: F811
    _, page = _answered(client, "Does Revolut work in Japan?")
    assert any("We have not checked Revolut itself." in one for one in page.context["answer"].lines)


def test_the_terminal_needs_no_place(client, world):  # noqa: F811
    address, page = _answered(client, "Should I pay in local currency or in euros on the terminal?")
    assert address == "/ask/?about=terminal"
    assert page.context["answer"].lead == "You can choose the local money."
    assert "https://finance.ec.europa.eu/" in page.content.decode()


def test_average_pay_is_an_average_and_says_so(client, world):  # noqa: F811
    _, page = _answered(client, "Is 3000 euros a good salary in Japan?")
    answer = page.context["answer"]

    assert answer.lead == "About 432\u00a0000 JPY a month"
    assert "across all jobs, before tax" in answer.note
    assert "3000 EUR is about 523\u00a0500 JPY." in answer.lines
    assert any("many people earn less" in line for line in answer.lines)


def test_two_known_places_go_to_the_comparison(client, world):  # noqa: F811
    assert _ask(client, "Is Tokyo cheaper than Warsaw?")["Location"] == (
        "/my-day/?home=JP%3Atokyo&there=PL%3Awarsaw"
    )


def test_a_place_alone_opens_its_guide(client, world):  # noqa: F811
    assert _ask(client, "Tokyo")["Location"] == "/city/JP/tokyo/"


def test_the_home_field_answers_a_gap_and_still_converts(client, world):  # noqa: F811
    url = reverse("quick_phrase")
    assert client.post(url, {"phrase": "How much is a coffee in Vienna?"})["Location"] == (
        "/ask/?about=price&named=AT"
    )
    assert client.post(url, {"phrase": "100 EUR in Tokyo"})["Location"].startswith("/?convert=1")


@pytest.mark.parametrize(
    "query",
    [
        {"about": "price", "named": "<b>x</b>", "thing": "gold", "place": "JP"},
        {"about": "pay", "place": "JP", "amount": "-5", "currency": "EUR"},
        {"about": "pay", "place": "JP", "amount": "NaN", "currency": "EUR"},
        {"about": "pay", "place": "JP", "amount": "1e999", "currency": "EUR"},
        {"about": "holidays", "place": "JP", "on": "13-45"},
        {"about": "enough", "place": "JP", "named": "osaka", "days": "9" * 9},
        {"about": "price", "place": "JP", "days": "\u0662", "people": "\u00b2"},
        {"about": "terminal", "place": "XX"},
        {"about": "compare", "named": "HU", "other": "XX:none"},
        {"about": "guide", "named": "GR"},
        {"about": "rate"},
        {"named": "GR"},
    ],
)
def test_a_made_up_address_never_breaks_or_echoes(client, world, query):  # noqa: F811
    response = client.get(reverse("ask"), query)
    assert response.status_code in {200, 303}
    assert b"<b>x</b>" not in response.content


def test_every_token_of_the_closed_lists_has_a_name():
    for token in UNLISTED_COUNTRIES:
        assert shown_name(token)
    for name in OTHER_PLACE_NAMES:
        assert shown_name(name.replace(" ", "-")), name
    assert not set(THINGS) & set(SERVICES)


# --- Days ----------------------------------------------------------------------------------------


def _holiday(iso2: str, day: date, name: str) -> None:
    PublicHolidayObservation.objects.create(
        country=Country.objects.get(iso2=iso2),
        date=day,
        name=name,
        holiday_types=["Public"],
        national_holiday=True,
        source_name="Calendar",
        source_url="https://example.com/calendar",
        source_retrieved_at=timezone.now(),
        is_published=True,
    )


def test_a_named_day_is_looked_up_the_next_time_it_comes(client, world):  # noqa: F811
    _holiday("JP", date(2031, 1, 6), "Epiphany")
    _holiday("JP", date(2030, 5, 3), "Constitution Day")
    _holiday("JP", date(2030, 5, 5), "Children's Day")
    _holiday("JP", date(2031, 4, 11), "Good Friday")
    today = date(2030, 5, 4)

    def find(token):
        return find_days_off(token, country_code="JP", city_slug="tokyo", today=today)

    assert [one.name for one in find("01-06").days] == ["Epiphany"]
    assert find("01-07").days == ()
    # The month is not over, so it is this year's; the 3rd has passed but belongs to it.
    assert [one.date.day for one in find("05").days] == [3, 5]
    assert find("good-friday").first == date(2031, 4, 11)
    assert find("thanksgiving") is None
    # Our calendar holds nothing for 2030 in a country without entries.
    assert find_days_off("01-06", country_code="TH", city_slug="", today=today) is None
    assert find_days_off("sunday", country_code="JP", city_slug="", today=today) is None


def test_the_page_answers_about_the_named_day(client, world):  # noqa: F811
    today = timezone.localdate()
    first = date(today.year + 1, 1, 6)
    # The days of the fixture move with the calendar and may fall on the days asked about.
    PublicHolidayObservation.objects.all().delete()
    _holiday("JP", first, "Epiphany")
    yes = client.get(reverse("ask"), {"about": "holidays", "place": "JP", "on": "01-06"})
    no = client.get(reverse("ask"), {"about": "holidays", "place": "JP", "on": "01-08"})
    month = client.get(reverse("ask"), {"about": "holidays", "place": "JP", "on": "01"})
    sunday = client.get(reverse("ask"), {"about": "holidays", "place": "JP", "on": "sunday"})

    assert yes.context["answer"].question == "Is 6 January a public holiday in Japan?"
    assert yes.context["answer"].lead == "Yes" and "Epiphany" in yes.context["answer"].note
    assert no.context["answer"].lead == "No"
    assert "Epiphany" in month.content.decode()
    assert "We do not know which shops open on Sundays." in sunday.content.decode()


@pytest.mark.parametrize("token", ["02-29", "12-31", "05", "easter", "sunday"])
def test_real_days_are_kept(token):
    assert known_date(token) == token


@pytest.mark.parametrize("token", ["", "00", "02-30", "13", "1-1", "05-00", "05-03x", "eastern"])
def test_other_days_are_dropped(token):
    assert known_date(token) == ""


def test_a_city_with_a_guide_has_left_the_list_of_the_others():
    guided = {token.partition(":")[2].replace("-", " ") for token in _CITY_CENTRES}
    assert guided and not guided & set(OTHER_PLACE_NAMES)


def test_money_of_another_country_gets_a_straight_answer(client, world):  # noqa: F811
    url, page = _answered(client, "Can I pay with zlotys in Tokyo?")

    assert url == "/ask/?about=currency&place=JP%3Atokyo&currency=PLN"
    assert page.context["answer"].lead.endswith("JPY")
    assert "We have found no source that says shops take PLN" in page.context["answer"].caveat


def test_the_money_of_the_place_itself_needs_no_warning(client, world):  # noqa: F811
    url, page = _answered(client, "Do they use yen in Tokyo?")
    assert "currency=" not in url
    assert page.context["answer"].caveat == ""


def test_what_a_sum_buys_never_makes_up_a_number_of_days(client, world):  # noqa: F811
    response = _ask(client, "What can I buy with 50 pounds in Tokyo?")
    assert "/enough/" not in response["Location"]
    assert "destination_city_slug=tokyo" in response["Location"]
    assert "amount=50&source_currency=GBP&destination_currency=JPY" in response["Location"]


def test_the_cities_of_a_country_are_shown_and_not_ranked(client, world):  # noqa: F811
    _, page = _answered(client, "Which city in Japan is the cheapest?")
    answer = page.context["answer"]

    assert answer.lead == "We cannot name one yet."
    assert answer.note == "We have checked only one city there."
    assert [name for name, _said, _note in answer.rows] == ["Tokyo"]


def test_a_rate_of_a_past_day_opens_that_day(client, world, monkeypatch):  # noqa: F811
    monkeypatch.setattr("apps.exchange.ask_answers.last_day_with_a_rate", lambda: date(2026, 3, 2))
    response = _ask(client, "What was the dollar rate yesterday?")
    assert "source_currency=USD" in response["Location"]
    assert "rate_mode=historical&requested_date=2026-03-01" in response["Location"]


@pytest.mark.parametrize(
    ("token", "year", "found"),
    [
        ("-1", 0, date(2026, 3, 1)),
        ("03-01", 0, date(2026, 3, 1)),
        ("03-05", 0, date(2025, 3, 5)),
        ("03-05", 2020, date(2020, 3, 5)),
        ("02-29", 0, date(2024, 2, 29)),
        ("02-29", 2021, None),
        ("05", 0, None),
        ("", 0, None),
    ],
)
def test_the_day_of_a_rate(token, year, found):
    assert past_day(token, year=year, today=date(2026, 3, 2)) == found
