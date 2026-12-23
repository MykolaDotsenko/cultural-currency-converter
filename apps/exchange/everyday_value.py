"""Line up reviewed everyday prices from two places for one conversion result."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from apps.culture.models import TypicalPriceCategory

MAX_EVERYDAY_ROWS = 3
MAX_SIDE_BY_SIDE_ROWS = 4

PriceComponent = Mapping[str, object]


@dataclass(frozen=True, slots=True)
class EverydayValueRow:
    """The same kind of purchase at home and at the destination, each with its own evidence."""

    category: str
    source: PriceComponent | None
    destination: PriceComponent


def _category_label(value: object) -> str:
    try:
        category = TypicalPriceCategory(str(value))
    except ValueError:
        return ""
    return "" if category is TypicalPriceCategory.OTHER else str(category.label)


def _pair(
    source_prices: Sequence[PriceComponent],
    destination_prices: Sequence[PriceComponent],
) -> tuple[EverydayValueRow, ...]:
    remaining = list(source_prices)
    paired: list[EverydayValueRow] = []
    alone: list[EverydayValueRow] = []
    for destination in destination_prices:
        label = _category_label(destination.get("category"))
        # "Other" is not one kind of purchase, so two of them are not a pair.
        match = next(
            (
                price
                for price in remaining
                if label and price.get("category") == destination.get("category")
            ),
            None,
        )
        if match is not None:
            remaining.remove(match)
        (alone if match is None else paired).append(
            EverydayValueRow(category=label, source=match, destination=destination)
        )
    return tuple(paired + alone)


def build_everyday_rows(
    source_prices: Sequence[PriceComponent],
    destination_prices: Sequence[PriceComponent],
) -> tuple[EverydayValueRow, ...]:
    """Pair prices by category, comparable rows first.

    This only arranges prices that were already reviewed and counted. It never fills a gap,
    averages two prices or says which place is cheaper.
    """

    return _pair(source_prices, destination_prices)[:MAX_EVERYDAY_ROWS]


@dataclass(frozen=True, slots=True)
class SideBySideRow:
    """One kind of purchase in two places. A place without a reviewed price stays empty."""

    category: str
    left: PriceComponent | None
    right: PriceComponent | None


def build_side_by_side_rows(
    left_prices: Sequence[PriceComponent],
    right_prices: Sequence[PriceComponent],
) -> tuple[SideBySideRow, ...]:
    """Pair prices of two equal places: shared kinds first, then what only one place has."""

    rows = [
        SideBySideRow(category=row.category, left=row.source, right=row.destination)
        for row in _pair(left_prices, right_prices)
    ]
    used = [row.left for row in rows if row.left is not None]
    rows += [
        SideBySideRow(category=_category_label(price.get("category")), left=price, right=None)
        for price in left_prices
        if not any(price is item for item in used)
    ]
    return tuple(rows[:MAX_SIDE_BY_SIDE_ROWS])
