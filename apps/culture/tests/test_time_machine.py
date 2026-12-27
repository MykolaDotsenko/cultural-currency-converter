from __future__ import annotations

import html
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from PIL import Image

from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.period_photos import PERIOD_PHOTO_WIDTHS, PERIOD_PHOTOS, period_photo_component
from apps.culture.time_machine import year_range
from apps.culture.time_machine_presentation import (
    FEATURED_STOPS,
    conversion_time_link,
    country_time_link,
)


@pytest.fixture(autouse=True)
def _development_assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def visit(client):
    def _visit(**query):
        response = client.get(reverse("time_machine"), query)
        return response, " ".join(response.content.decode().split())

    return _visit


@pytest.mark.django_db
def test_the_start_page_asks_the_question_of_the_day_without_giving_it_away(visit):
    response, text = visit()

    assert response.status_code == 200
    assert "Riddle of the day" in text.split("<footer")[0]
    assert "Guess the sum" in text
    assert "guess=" not in text
    assert "Years when money itself changed" in text


@pytest.mark.django_db
def test_a_trip_explains_the_sum_the_money_and_the_method(visit):
    response, text = visit(country="FI", year=1972, amount="100", to="JP")

    assert response.status_code == 200
    assert "100 markkaa in 1972 is worth about" in text
    assert "€150" in text
    assert "Prices are about 8.9 times what they were." in text
    assert "People paid in markkaa" in text
    assert "100 markkaa became" in text
    assert "€10 of shopping cost" in text
    assert "not of wages, rent or one person" in text
    assert "World Bank" in text and "CC BY 4.0" in text
    assert "Aleksanterinkatu, Helsinki, November 1968" in text
    assert "<title> 100 markkaa in Finland, 1972 · Time machine" in text
    assert "How prices climbed in Finland" in text


@pytest.mark.django_db
def test_todays_money_can_travel_back(visit):
    response, text = visit(country="FI", year=1972, amount="150", direction="now")

    assert response.status_code == 200
    assert "€150 today was worth about" in text
    assert "100 markkaa" in text


@pytest.mark.django_db
def test_shillings_and_burgers_make_the_sum_tangible(visit):
    _response, text = visit(country="GB", year=1965, amount="2.75")
    assert "Out loud, that was 2 pounds, 15 shillings." in text

    _response, text = visit(country="JP", year=1990, amount="10000")
    assert "A Big Mac cost ¥370" in text
    assert "bought about 27" in text


@pytest.mark.django_db
def test_missing_evidence_is_said_and_points_to_the_first_year_that_has_it(visit):
    _response, text = visit(country="PL", year=1985, amount="100000", to="JP")

    assert "jump to 1994" in text
    assert "We have no yearly rates for Poland" in text
    assert "goods could be scarce" in text

    _response, text = visit(country="FI", year=1965, amount="100", to="SG")
    assert "Yearly rates for this pair start in 1981." in text


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("guess", "verdict"),
    [
        ("40", "It was worth more than you thought."),
        ("150", "You got it."),
        ("400", "It was worth less than you thought."),
    ],
)
def test_a_guess_gets_a_friendly_answer(visit, guess, verdict):
    _response, text = visit(country="FI", year=1972, amount="100", guess=guess)

    assert f"You guessed €{guess}." in text
    assert verdict in text


@pytest.mark.django_db
@pytest.mark.parametrize("guess", ["", "0", "-5", "1e9", "<b>", "99999999999", "²"])
def test_a_broken_guess_is_ignored(visit, guess):
    response, text = visit(country="FI", year=1972, amount="100", guess=guess)

    assert response.status_code == 200
    assert "You guessed" not in text


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("query", "message"),
    [
        ({"country": "PL", "year": 1965, "amount": "100"}, "choose a year from 1970 to 2024"),
        ({"country": "FI", "year": 1972, "amount": "0"}, "Enter an amount above zero."),
        ({"country": "FI", "year": 1972, "amount": "1,500"}, "This amount is ambiguous"),
        ({"country": "JP", "year": 1972, "amount": "10.5"}, "at most 0 decimal places"),
        ({"country": "XX", "year": 1972, "amount": "10"}, "Choose one from the list"),
        ({"country": "FI"}, "Enter a year."),
        ({"country": "FI", "year": "soon", "amount": "10"}, "Enter a year such as 1972."),
    ],
)
def test_a_trip_that_cannot_happen_says_what_to_fix(visit, query, message):
    response, text = visit(**query)

    assert response.status_code == 400
    assert message in text
    assert "That trip needs a small fix." in text


@pytest.mark.django_db
def test_country_names_read_naturally_inside_sentences(visit):
    _response, text = visit(country="US", year=1985, amount="100", to="GB")

    assert "How prices climbed in the United States" in text
    assert "buys in the United Kingdom now" in text
    assert "The United States has paid in US dollars" in text


@pytest.mark.django_db
def test_the_home_page_asks_the_same_question_as_the_time_machine(client):
    home = client.get("/").context["riddle"]
    start = client.get(reverse("time_machine")).context["riddle"]

    assert home == start
    assert client.get(home["url"]).status_code == 200


@pytest.mark.django_db
def test_a_country_and_a_year_are_enough_to_travel(client):
    start = client.get("/").context["birth_year"]["form"]
    assert start["country"].value() == "FI"

    page = client.get(reverse("time_machine"), {"country": "JP", "year": "1985"})
    assert page.status_code == 200
    assert page.context["trip"]["year"] == 1985

    for year in ("1700", "", "soon"):
        page = client.get(reverse("time_machine"), {"country": "JP", "year": year})
        assert page.status_code == 400
        assert page.context["form"].errors["year"]


@pytest.mark.django_db
def test_income_puts_the_sum_against_the_whole_economy(visit):
    _response, text = visit(country="FI", year=1972, amount="100")
    assert "100 markkaa was about 2.8 days of income per person" in text
    assert "times as much income then." in text
    assert "not a wage" in text

    _response, text = visit(country="JP", year=1972, amount="1000")
    assert "¥1000 was about 39% of a day’s income per person" in text  # noqa: RUF001

    _response, text = visit(country="PL", year=1992, amount="100000")
    assert "of income per person</p>" not in text


@pytest.mark.django_db
def test_a_friend_gets_the_question_without_the_answer(client, visit):
    _response, text = visit(country="FI", year=1972, amount="100")
    assert "ask=1" in text

    response, text = visit(country="FI", year=1972, amount="100", ask="1")
    assert response.status_code == 200
    assert "Can you guess? 100 markkaa in Finland, 1972" in text
    assert "is worth about" not in text
    assert "trip of the day" not in text
    assert text.count("guess=") == 3
    head = text[: text.index("</head>")]
    assert "Take a guess." in head
    assert "€" not in head
    for option in response.context["question"]["options"]:
        assert "You guessed" in client.get(option["url"]).content.decode()


@pytest.mark.django_db
def test_a_question_that_cannot_be_asked_shows_the_trip(visit):
    response, text = visit(country="FI", year=1972, amount="150", direction="now", ask="1")

    assert response.status_code == 200
    assert "€150 today was worth about" in text
    assert "Would a friend guess it?" not in text


@pytest.mark.django_db
def test_a_shared_link_previews_the_street_of_that_year(visit):
    _response, text = visit(country="FI", year=1972, amount="100")

    assert 'property="og:title" content="100 markkaa in Finland, 1972"' in text
    assert "About €150 today." in text
    # JPEG, because several messengers skip WebP. The address picks the street of that year.
    assert 'content="http://testserver/country/FI/landmark.jpg?year=1972"' in text


@pytest.mark.django_db
def test_surprise_me_always_lands_on_a_working_trip(client):
    for _attempt in range(25):
        response = client.get(reverse("time_machine"), {"surprise": "1"}, follow=True)
        assert response.status_code == 200
        assert len(response.redirect_chain) == 1


@pytest.mark.django_db
@pytest.mark.parametrize("iso2", sorted(MONEY_COUNTRIES))
def test_every_link_on_a_trip_works(client, iso2):
    first, last = year_range(iso2)
    for year in (first, last):
        amount = MONEY_COUNTRIES[iso2].era(year).sample_amount
        page = client.get(
            reverse("time_machine"), {"country": iso2, "year": year, "amount": amount}
        )
        trip = page.context["trip"]
        links = [stop["url"] for stop in trip["stops"]]
        links += [trip[key]["url"] for key in ("previous", "next") if trip[key]]
        links += [trip[key]["url"] for key in ("burger", "journey") if (trip[key] or {}).get("url")]
        links += [place["url"] for place in trip["elsewhere"][:3]]
        for link in links:
            assert client.get(link).status_code == 200, link


@pytest.mark.django_db
def test_featured_stops_open(client):
    page = client.get(reverse("time_machine"))

    assert len(page.context["featured_stops"]) == len(FEATURED_STOPS)
    for stop in page.context["featured_stops"]:
        assert client.get(stop["url"]).status_code == 200


def test_a_conversion_links_to_its_own_year_only_when_the_money_matches():
    link = conversion_time_link(
        country_code="FI", currency_code="FIM", amount=Decimal("100"), year=1990
    )
    assert link is not None
    assert link["label"] == "What is 100 markkaa from 1990 worth in Finland today?"
    assert "direction" not in link["href"]

    current = conversion_time_link(
        country_code="FI", currency_code="EUR", amount=Decimal("100"), year=None
    )
    assert current is not None
    assert current["label"] == "What was €100 worth in Finland in 1980?"
    assert "direction=now" in current["href"]

    for mismatch in (
        {"country_code": "FI", "currency_code": "EUR", "amount": Decimal(10), "year": 1990},
        {"country_code": "FI", "currency_code": "USD", "amount": Decimal(10), "year": None},
        {"country_code": "FI", "currency_code": "EUR", "amount": Decimal(0), "year": None},
        {"country_code": "BR", "currency_code": "BRL", "amount": Decimal(10), "year": None},
        {"country_code": "JP", "currency_code": "JPY", "amount": Decimal("1.5"), "year": None},
        {"country_code": "FI", "currency_code": "FIM", "amount": Decimal(10), "year": 1950},
    ):
        assert conversion_time_link(**mismatch) is None


def test_country_links_exist_only_for_countries_with_a_record():
    assert "country=PL" in country_time_link("PL")["href"]
    assert country_time_link("PL")["year"] == 1980
    assert country_time_link("BR") is None


def test_a_look_back_starts_with_the_first_year_a_country_has():
    for iso2 in MONEY_COUNTRIES:
        link = country_time_link(iso2)
        assert link["year"] == max(1980, year_range(iso2)[0])
        assert f"year={link['year']}" in link["href"]


def test_period_photos_are_licensed_light_and_shown_only_in_their_years():
    root = Path(settings.BASE_DIR) / "static"
    credits_text = (root / "images/period-photos/README.md").read_text(encoding="utf-8")
    for photo in PERIOD_PHOTOS:
        assert photo.source_url in credits_text
        assert photo.licence in credits_text
        for width in PERIOD_PHOTO_WIDTHS:
            path = root / photo.static_path(width)
            assert path.stat().st_size < 330_000, path
            with Image.open(path) as image:
                assert image.width == width
                assert abs(image.height - photo.height * width / photo.width) <= 1
        assert period_photo_component(photo.country_code, photo.first_year) is not None
        assert period_photo_component(photo.country_code, photo.last_year + 1) is None
    files = {path.name for path in (root / "images/period-photos").glob("*.webp")}
    assert len(files) == len(PERIOD_PHOTOS) * len(PERIOD_PHOTO_WIDTHS)


@pytest.mark.django_db
def test_a_year_before_the_record_offers_the_first_year_with_prices(visit, client):
    response, page = visit(country="PL", year="1965", amount="120")

    assert response.status_code == 400
    assert "See 1970 instead" in page
    address = page.partition('qa-secondary-button" href="')[2].partition('"')[0]
    assert address == "?country=PL&amp;year=1970&amp;amount=120"
    assert client.get(reverse("time_machine") + html.unescape(address)).status_code == 200


@pytest.mark.django_db
def test_no_other_year_is_offered_when_the_sum_is_wrong_too(visit):
    _response, page = visit(country="PL", year="1965", amount="abc")

    assert "instead" not in page.partition("time-machine-errors")[2].partition("</form>")[0]
