"""The wallet: each note in the money of the person, what it pays for and which ones to take out."""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO

from PIL import Image

from apps.culture.cash import load_cash
from apps.exchange.tests.test_usual_day import _assets as _assets
from apps.exchange.tests.test_usual_day import page as page
from apps.exchange.tests.test_usual_day import priced_places as priced_places
from apps.exchange.wallet import build_wallet


def test_only_the_note_is_handed_over_when_a_value_is_both_a_note_and_a_coin():
    cash = load_cash()["IDR"]
    assert Decimal(1000) in cash.notes and Decimal(1000) in cash.coins
    wallet = build_wallet(cash, units_per_home=None, prices={}, asked=Decimal(1000))
    assert [piece.needed for piece in wallet.notes if piece.value == 1000] == [1]
    assert [piece.needed for piece in wallet.coins if piece.value == 1000] == [0]


def test_the_first_visit_needs_no_typing(page):
    response, text = page("wallet")
    assert response.status_code == 200
    wallet = response.context["wallet"]
    assert "What a note pays for is counted by our prices in Tokyo." in text
    # 10 000 yen at 174.5 yen for a euro; a meal costs up to 2000 yen.
    assert "57.30 EUR" in text or "57.3 EUR" in text
    assert "Pays for 5 meals out" in text
    assert wallet["handful"] == ""


def test_a_sum_is_answered_in_notes_and_coins(page):
    response, text = page("wallet", there="JPY", sum="4300")
    assert response.status_code == 200
    assert "2 × 2000 + 3 × 100" in text  # noqa: RUF001


def test_a_sum_that_cannot_be_read_does_not_hide_the_notes(page):
    response, text = page("wallet", there="JPY", sum="84.5")
    assert response.status_code == 422
    assert "This money has no cents." in text
    assert "10 000" in text.replace("\N{NARROW NO-BREAK SPACE}", " ").replace("\xa0", " ")


def test_without_a_rate_the_notes_stand_without_a_picture(page):
    response, text = page("wallet", there="JPY", failing="JPY")
    assert response.status_code == 200
    assert "The rate is not available right now" in text
    assert response.context["wallet"]["picture_url"] == ""
    assert page("wallet_picture", there="JPY", failing="JPY")[0].status_code == 404


def test_the_same_money_has_no_worth_beside_it(page):
    response, text = page("wallet", there="EUR", home="EUR")
    assert response.status_code == 200
    assert "The rate is not available" not in text


def test_an_unknown_currency_is_a_mistake_in_words(page):
    assert page("wallet", there="XXX")[0].status_code == 422


def test_the_page_says_that_the_drawings_are_not_copies(page):
    assert "we show no copies of money in use" in page("wallet")[1]


def test_the_picture_can_be_kept(page):
    response, _text = page("wallet_picture", there="JPY")
    assert response.status_code == 200
    assert Image.open(BytesIO(response.content)).size == (1200, 630)
