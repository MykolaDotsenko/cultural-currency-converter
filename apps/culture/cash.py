"""Which notes and coins each currency has, as its central bank or mint lists them.

The list is short, changes rarely and ships with the code. A currency without an official list has
no entry; nothing is guessed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from apps.culture.provenance import is_valid_provenance_url

_DATA = Path(__file__).with_name("data") / "cash.json"


@dataclass(frozen=True, slots=True)
class CashSource:
    name: str
    url: str


@dataclass(frozen=True, slots=True)
class Cash:
    """The notes and coins of one currency, from the largest to the smallest."""

    code: str
    notes: tuple[Decimal, ...]
    coins: tuple[Decimal, ...]
    sources: tuple[CashSource, ...]
    remark: str
    checked: date

    @property
    def pieces(self) -> tuple[Decimal, ...]:
        """Every value a person can hand over. A value may be both a note and a coin."""

        return tuple(sorted({*self.notes, *self.coins}, reverse=True))


def _values(code: str, texts: list[str]) -> tuple[Decimal, ...]:
    values = [Decimal(text) for text in texts]
    if values != sorted(set(values)) or any(value <= 0 for value in values):
        raise ValueError(f"The notes or coins of {code} are not a rising list.")
    return tuple(reversed(values))


@lru_cache(maxsize=1)
def load_cash() -> dict[str, Cash]:
    raw = json.loads(_DATA.read_text(encoding="utf-8"))
    checked = date.fromisoformat(raw["checked"])
    found = {}
    for code, row in raw["currencies"].items():
        sources = tuple(CashSource(name, url) for name, url in row["sources"])
        if not sources or not all(is_valid_provenance_url(source.url) for source in sources):
            raise ValueError(f"The notes and coins of {code} have no usable source.")
        found[code] = Cash(
            code=code,
            notes=_values(code, row["notes"]),
            coins=_values(code, row["coins"]),
            sources=sources,
            remark=row.get("remark", ""),
            checked=checked,
        )
    return found


def make_up(amount: Decimal, pieces: tuple[Decimal, ...]) -> tuple[dict[Decimal, int], Decimal]:
    """The fewest pieces for a sum, and the part too small for any coin.

    Taking the largest piece first is enough here: every list in the data is built so that it also
    gives the fewest pieces.
    """

    counts: dict[Decimal, int] = {}
    left = amount
    for piece in sorted(pieces, reverse=True):
        count = int(left // piece)
        if count:
            counts[piece] = count
            left -= piece * count
    return counts, left
