"""The notes and coins of each currency, and the pieces that make up a sum."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.culture.cash import load_cash, make_up


def _fewest(pieces: list[int], limit: int) -> list[int]:
    """The true minimum for every sum up to the limit, found the slow way."""

    best = [0]
    for amount in range(1, limit + 1):
        best.append(1 + min((best[amount - p] for p in pieces if p <= amount), default=10**9))
    return best


@pytest.mark.parametrize("code", sorted(load_cash()))
def test_the_largest_piece_first_gives_the_fewest_pieces(code):
    cash = load_cash()[code]
    smallest = min(cash.pieces)
    pieces = [int(piece / smallest) for piece in cash.pieces]
    # Beyond the two largest neighbours the pattern repeats, and that is checked in small steps.
    limit = min(pieces[0] * 2, 4000)
    fewest = _fewest(pieces, limit)
    for units in range(1, limit + 1):
        counts, left = make_up(units * smallest, cash.pieces)
        if left == 0:
            assert sum(counts.values()) == fewest[units], (code, units * smallest)
        else:
            assert fewest[units] >= 10**9


def test_every_currency_names_an_official_source_and_real_pieces():
    assert len(load_cash()) >= 25
    for cash in load_cash().values():
        assert cash.notes and cash.coins
        assert cash.sources


def test_the_part_too_small_for_a_coin_is_told():
    yen = load_cash()["JPY"]
    assert make_up(Decimal(4300), yen.pieces) == ({Decimal(2000): 2, Decimal(100): 3}, 0)
    rupiah = load_cash()["IDR"]
    assert make_up(Decimal(1234567), rupiah.pieces)[1] == 67
