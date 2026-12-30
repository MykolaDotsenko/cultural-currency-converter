"""A look into a foreign wallet: each note and coin in the money a person thinks in."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from apps.culture.cash import Cash, make_up
from apps.culture.models import TypicalPriceCategory
from apps.culture.services import TypicalPriceContext

# What people buy with notes and coins. A hotel night is paid another way.
_BOUGHT = (
    TypicalPriceCategory.CASUAL_MEAL,
    TypicalPriceCategory.MUSEUM,
    TypicalPriceCategory.BURGER,
    TypicalPriceCategory.COFFEE,
    TypicalPriceCategory.TRANSIT,
)
# "Forty rides" says nothing about a note, so a big one is described by the big things only.
MOST_OF_ONE_THING = 20


@dataclass(frozen=True, slots=True)
class Buys:
    """How many of one thing a piece pays for, by the upper end of its price."""

    category: str
    count: int


@dataclass(frozen=True, slots=True)
class Piece:
    value: Decimal
    is_note: bool
    worth: Decimal | None
    buys: Buys | None
    # How many of these make up the sum a person asked about.
    needed: int = 0


@dataclass(frozen=True, slots=True)
class Wallet:
    notes: tuple[Piece, ...]
    coins: tuple[Piece, ...]
    left_over: Decimal


def _buys(value: Decimal, prices: Mapping[str, TypicalPriceContext]) -> Buys | None:
    """The dearest everyday thing that this piece still pays for."""

    fitting = []
    for category in _BOUGHT:
        price = prices.get(category)
        if price is None:
            continue
        upper = price.amount_high or price.amount_low
        count = int(value // upper) if upper > 0 else 0
        if 1 <= count <= MOST_OF_ONE_THING:
            fitting.append((upper, Buys(str(category), count)))
    return max(fitting, key=lambda pair: pair[0])[1] if fitting else None


def build_wallet(
    cash: Cash,
    *,
    units_per_home: Decimal | None,
    prices: Mapping[str, TypicalPriceContext],
    asked: Decimal | None = None,
) -> Wallet:
    counts, left_over = make_up(asked, cash.pieces) if asked else ({}, Decimal(0))

    def piece(value: Decimal, *, is_note: bool) -> Piece:
        # A value that is both a note and a coin is handed over as the note.
        counted = is_note or value not in cash.notes
        return Piece(
            value=value,
            is_note=is_note,
            worth=None if units_per_home is None else value / units_per_home,
            buys=_buys(value, prices),
            needed=counts.get(value, 0) if counted else 0,
        )

    return Wallet(
        notes=tuple(piece(value, is_note=True) for value in cash.notes),
        coins=tuple(piece(value, is_note=False) for value in cash.coins),
        left_over=left_over,
    )
