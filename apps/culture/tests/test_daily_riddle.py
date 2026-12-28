from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

import pytest
from django.urls import reverse
from django.utils import timezone, translation

from apps.culture.daily_riddle import FIRST_DAY, MAX_TRIES, Closeness, judge, play, riddle_of
from apps.culture.daily_riddle_presentation import (
    build_riddle_component,
    parse_tried,
    riddle_question,
)

DAY = date(2026, 12, 25)


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def ask(client, monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda *_args, **_kwargs: DAY)

    def visit(prefix="", **query):
        response = client.get(prefix + reverse("daily_riddle"), query)
        return response, " ".join(response.content.decode().split())

    return visit


def test_everyone_gets_one_riddle_a_day_and_another_country_tomorrow():
    days = [riddle_of(FIRST_DAY + timedelta(days=offset)) for offset in range(400)]

    assert days[24] == riddle_of(DAY)
    for today, tomorrow in pairwise(days):
        assert today.trip.country != tomorrow.trip.country
        assert today.asks_for_today != tomorrow.asks_for_today
    for riddle in days:
        # Large enough to have a feel for, small enough to type.
        assert 2 <= riddle.answer < 1_000_000, riddle
        assert riddle_question(riddle)["unit"]


@pytest.mark.parametrize(
    ("guess", "closeness", "too_low"),
    [
        ("90", Closeness.HIT, True),
        ("110", Closeness.HIT, False),
        ("89", Closeness.CLOSE, True),
        ("80", Closeness.CLOSE, True),
        ("125", Closeness.CLOSE, False),
        ("126", Closeness.WARM, False),
        ("50", Closeness.WARM, True),
        ("200", Closeness.WARM, False),
        ("49", Closeness.FAR, True),
        ("201", Closeness.FAR, False),
    ],
)
def test_closeness_is_counted_in_times_both_ways(guess, closeness, too_low):
    one = judge(Decimal(guess), Decimal(100))
    assert (one.closeness, one.too_low) == (closeness, too_low)


def test_nothing_counts_after_the_right_guess_or_after_the_last():
    riddle = riddle_of(DAY)
    wrong = tuple(Decimal(number) for number in range(1, 9))

    assert len(play(riddle, wrong)) == MAX_TRIES
    assert len(play(riddle, (wrong[0], riddle.answer, wrong[1]))) == 2


@pytest.mark.parametrize("text", ["a", "1_-2", "1e5", "0", "1_0", "1.2.3", "9" * 81, "\u0661"])
def test_a_rewritten_address_starts_the_game_again(text):
    assert parse_tried(text) is None


def test_the_shared_words_give_nothing_away():
    riddle = riddle_of(DAY)
    tries = play(riddle, (Decimal(1), riddle.answer * 2, riddle.answer))
    for language in ("en", "uk"):
        with translation.override(language):
            component = build_riddle_component(riddle, tries, is_today=True)
        words = component["result"]["share_text"]

        assert "3/5" in words
        assert words.endswith("\u2b1c\U0001f7e7\U0001f7e9")
        for secret in ("Japan", "Япон", "1965", "5000", component["result"]["answer"]):
            assert secret not in words + component["share_path"]


@pytest.mark.django_db
def test_a_game_goes_from_a_guess_to_the_answer(ask):
    response, text = ask()
    assert response.status_code == 200
    assert "5 guesses left" in text
    assert "It was about" not in text

    _response, text = ask(day=DAY.isoformat(), guess="10")
    assert "It was more" in text
    assert "4 guesses left" in text
    assert 'name="tried" value="10"' in text

    _response, text = ask(day=DAY.isoformat(), tried="10", guess="1 050")
    assert "Right, in 2 guesses" in text
    assert "¥1070" in text
    assert "Copy the result" in text
    assert 'data-riddle-done="won"' in text


@pytest.mark.django_db
@pytest.mark.parametrize("guess", ["", "soon", "0", "-5", "10"])
def test_a_mistake_costs_no_guess(ask, guess):
    response, text = ask(day=DAY.isoformat(), tried="10", guess=guess)

    assert response.status_code == 422
    assert "4 guesses left" in text
    assert 'id="riddle-error"' in text


@pytest.mark.django_db
def test_tomorrow_stays_a_secret_and_an_earlier_day_can_still_be_played(ask):
    for day in ("2026-12-26", "2020-01-01", "soon"):
        _response, text = ask(day=day)
        assert "Riddle of the day · 25 December" in text

    response, text = ask(day="2026-12-24")
    assert response.context["riddle"]["country_name"] == "Finland"
    # Only today's game is remembered by the browser.
    assert "data-riddle-today" not in text


@pytest.mark.django_db
def test_the_doors_to_the_riddle_do_not_tell_its_answer(client, monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda *_args, **_kwargs: DAY)
    for name in ("converter", "explore", "time_machine"):
        text = client.get(reverse(name)).content.decode()
        assert f'href="{reverse("daily_riddle")}"' in text.split("<footer")[0], name
        assert "¥1070" not in text, name


@pytest.mark.django_db
def test_the_riddle_speaks_ukrainian(ask):
    _response, text = ask(prefix="/uk", day="2026-12-24", tried="1_2_3_4_5")

    assert "Загадка дня · 24 грудня" in text
    assert "Цього разу не вгадано" in text
    assert "248" in text
