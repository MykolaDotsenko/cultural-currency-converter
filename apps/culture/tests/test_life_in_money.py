from __future__ import annotations

from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from PIL import Image

from apps.culture.life_in_money import birth_years, build_life, shared_ages
from apps.culture.life_in_money_presentation import build_life_component
from apps.culture.money_history import MONEY_COUNTRIES


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def visit(client):
    def _visit(name="life_in_money", prefix="", **query):
        response = client.get(prefix + reverse(name), query)
        return response, " ".join(response.content.decode(errors="replace").split())

    return _visit


def test_every_country_and_birth_year_gives_a_life():
    for country in MONEY_COUNTRIES.values():
        oldest, youngest = birth_years(country.iso2)
        for born in (oldest, 1960, 1985, youngest):
            life = build_life(country, born)
            years = [stop.year for stop in life.stops]
            assert years == sorted(set(years))
            assert life.first.year >= born
            assert all(stop.age == stop.year - born for stop in life.stops)
            assert all(stop.trip.amount_now == life.amount for stop in life.stops)
            assert build_life_component(life)["entries"]


def test_a_year_outside_the_record_is_refused():
    finland = MONEY_COUNTRIES["FI"]
    for born in (birth_years("FI")[0] - 1, birth_years("FI")[1] + 1):
        with pytest.raises(ValueError, match="birth year"):
            build_life(finland, born)


def test_the_change_of_money_stands_at_the_right_age():
    life = build_life(MONEY_COUNTRIES["FI"], 1968)

    [change] = life.changes
    assert (change.year, change.age) == (2002, 34)
    assert (change.before.code, change.after.code) == ("FIM", "EUR")


def test_a_change_before_the_life_is_not_told():
    assert build_life(MONEY_COUNTRIES["FI"], 2005).changes == ()


def test_new_pence_count_as_a_change_although_the_pound_stayed():
    [change] = build_life(MONEY_COUNTRIES["GB"], 1950).changes

    assert (change.year, change.age) == (1971, 21)
    assert change.before.name == change.after.name


def test_someone_older_than_the_record_starts_with_its_first_year():
    life = build_life(MONEY_COUNTRIES["GB"], 1950)

    assert life.before_the_record
    assert (life.first.year, life.first.age) == (1960, 10)
    # The first year already speaks for the ages close to it.
    assert [stop.age for stop in life.stops] == [10, 18, 30, 45, 60]


def test_the_drawer_keeps_the_sum_but_not_its_shopping():
    drawer = build_life(MONEY_COUNTRIES["FI"], 1968).drawer

    assert drawer.amount == 100
    assert drawer.counts_as.quantize(Decimal("0.01")) == Decimal("16.82")
    assert Decimal("0.05") < drawer.kept < Decimal("0.15")


def test_two_people_meet_only_at_ages_both_reached():
    one = build_life(MONEY_COUNTRIES["FI"], 1968)
    other = build_life(MONEY_COUNTRIES["UA"], 1990)

    assert [shared.age for shared in shared_ages(one, other)] == [7, 18, 30]


@pytest.mark.django_db
def test_the_page_reads_as_one_life(visit):
    response, text = visit(country="FI", born="1968")

    life = response.context["life"]
    assert response.status_code == 200
    assert (life["amount"], life["first_money"]) == ("€10", "5.58 markkaa")
    assert "New money: markka → euro" in text
    assert "/pictures/euro-starter-kit/" in text
    assert "would count as €16.80 today" in text
    assert "Two lives at the same age" not in text


@pytest.mark.django_db
def test_two_lives_stand_beside_each_other(visit):
    response, text = visit(country="FI", born="1968", other="UA", other_born="1990")

    assert response.status_code == 200
    assert "Two lives at the same age" in text
    assert text.count('class="qa-life"') == 2
    assert "other=UA" in response.context["share_url"]


@pytest.mark.django_db
def test_two_records_without_a_shared_age_say_so(visit):
    _response, text = visit(country="UA", born="2015", other="GB", other_born="1950")

    assert "share no age" in text


@pytest.mark.django_db
def test_without_a_question_the_page_shows_an_example(visit):
    response, text = visit()

    assert response.status_code == 200
    assert response.context["example"]
    assert "For example, born" in text


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("query", "field"),
    [
        ({"country": "FI", "born": "1800"}, "born"),
        ({"country": "FI", "born": "soon"}, "born"),
        ({"country": "FI", "born": ""}, "born"),
        ({"country": "XX", "born": "1980"}, "country"),
        ({"country": "FI", "born": "1980", "other": "UA"}, "other_born"),
        ({"country": "FI", "born": "1980", "other_born": "1990"}, "other"),
        ({"country": "FI", "born": "1980", "other": "UA", "other_born": "2090"}, "other_born"),
    ],
)
def test_a_wrong_answer_is_explained_beside_its_field(visit, query, field):
    response, text = visit(**query)

    assert response.status_code == 400
    assert set(response.context["form"].errors) == {field}
    assert f'href="#id_{field}"' in text


@pytest.mark.django_db
def test_the_second_person_stays_open_after_a_mistake(visit):
    _response, text = visit(country="FI", born="1980", other="UA")

    assert '<details class="qa-tool-form__more" open>' in text


@pytest.mark.django_db
def test_the_picture_can_be_saved(visit):
    response, _text = visit(name="life_in_money_picture", country="GB", born="1950")

    assert response["Content-Type"] == "image/jpeg"
    assert Image.open(BytesIO(response.content)).size == (1200, 630)
    assert visit(name="life_in_money_picture", country="GB", born="1")[0].status_code == 404


@pytest.mark.django_db
def test_the_page_speaks_ukrainian(client):
    text = client.get("/uk/time-machine/life/?country=FI&born=1968").content.decode()

    assert "Гроші одного життя" in text
    assert "34 роки" in text
    assert "New money" not in text


@pytest.mark.django_db
def test_other_pages_lead_here(client):
    address = reverse("life_in_money")
    for name in ("explore", "time_machine", "family_sum"):
        assert address in client.get(reverse(name)).content.decode().split("<footer")[0]
