"""A restaurant bill: the tip, the total and what each person pays."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, ROUND_UP, Decimal

MAX_BILL_PEOPLE = 30
MAX_TIP_PERCENT = Decimal(30)
ROUND_THE_BILL = "up"


@dataclass(frozen=True, slots=True)
class Bill:
    amount: Decimal
    tip: Decimal
    total: Decimal
    # Rounded up to the smallest coin, so that together it is never too little.
    each: Decimal
    people: int
    # The tip as a share of the bill, which a rounded bill does not know in advance.
    percent: Decimal


def rounded_bill(amount: Decimal, *, minor_units: int) -> Decimal:
    """The next sum with two leading figures: 47.30 becomes 48 and 387 becomes 390."""

    coin = Decimal(1).scaleb(-minor_units)
    step = max(Decimal(1).scaleb(amount.adjusted() - 1), coin)
    return (amount / step).to_integral_value(rounding=ROUND_UP) * step


def split_bill(amount: Decimal, *, tip: Decimal | str, people: int, minor_units: int) -> Bill:
    if amount <= 0 or people < 1:
        raise ValueError("A bill needs a sum and somebody to pay it.")
    coin = Decimal(1).scaleb(-minor_units)
    if tip == ROUND_THE_BILL:
        total = rounded_bill(amount, minor_units=minor_units)
    else:
        total = amount + (amount * Decimal(tip) / 100).quantize(coin, rounding=ROUND_HALF_UP)
    added = total - amount
    return Bill(
        amount=amount,
        tip=added,
        total=total,
        each=(total / people).quantize(coin, rounding=ROUND_UP),
        people=people,
        percent=(added * 100 / amount).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP),
    )
