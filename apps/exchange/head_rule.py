"""Find the simplest sum a person can do in the head to read foreign prices.

A rule is chosen by code from a dated reference rate and a short list of steps. The easiest rule
within the tolerance wins, and its real error is always known. It is a reading aid, never an
exact conversion.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from itertools import product

TOLERANCE = Decimal("0.05")
# A later rate further away than this deserves a new rule.
REVIEW_DRIFT = Decimal("0.03")
_MAX_SHIFT = 7
_MAX_EFFORT = 6


@dataclass(frozen=True, slots=True)
class HeadStep:
    text: str
    factor: Decimal
    effort: int


_NOTHING = HeadStep("", Decimal(1), 0)
_BIG_STEPS = (
    HeadStep("halve it", Decimal(1) / 2, 1),
    HeadStep("double it", Decimal(2), 1),
    HeadStep("triple it", Decimal(3), 2),
    HeadStep("take a third", Decimal(1) / 3, 2),
    HeadStep("halve it twice", Decimal(1) / 4, 2),
    HeadStep("double it twice", Decimal(4), 2),
)
_SMALL_STEPS = (
    HeadStep("add half", Decimal("1.5"), 2),
    HeadStep("add a tenth", Decimal("1.1"), 2),
    HeadStep("take away a tenth", Decimal("0.9"), 2),
    HeadStep("add a quarter", Decimal("1.25"), 3),
    HeadStep("take away a quarter", Decimal("0.75"), 3),
    HeadStep("add a fifth", Decimal("1.2"), 3),
    HeadStep("take away a fifth", Decimal("0.8"), 3),
    HeadStep("add a third", Decimal(4) / 3, 3),
    HeadStep("take away a third", Decimal(2) / 3, 3),
    HeadStep("take away a sixth", Decimal(5) / 6, 4),
    HeadStep("take away three tenths", Decimal("0.7"), 4),
    HeadStep("add four tenths", Decimal("1.4"), 4),
)
_COUNT_WORDS = ("", "a", "two", "three", "four", "five", "six", "seven")


@dataclass(frozen=True, slots=True)
class HeadRule:
    """Steps that turn an amount in one money into about the same amount in another."""

    steps: tuple[HeadStep, ...]
    rate: Decimal

    @property
    def factor(self) -> Decimal:
        factor = Decimal(1)
        for step in self.steps:
            factor *= step.factor
        return factor

    @property
    def error(self) -> Decimal:
        """Signed share by which the rule misses the rate: positive when it says too much."""

        return self.factor / self.rate - 1

    @property
    def error_percent(self) -> int:
        """The miss in whole percent, always rounded up so it is never understated."""

        return int((abs(self.error) * 100).to_integral_value(rounding=ROUND_CEILING))

    def walk(self, amount: Decimal) -> tuple[Decimal, ...]:
        values = [amount]
        for step in self.steps:
            values.append(values[-1] * step.factor)
        return tuple(values)


def _shift_step(places: int, typical: Decimal) -> HeadStep:
    """Moving the point, in the words that suit the prices a person will meet."""

    if places == 0:
        return _NOTHING
    factor = Decimal(1).scaleb(-places)
    size = abs(places)
    if places < 0:
        text = "add a zero" if size == 1 else f"add {_COUNT_WORDS[size]} zeros"
    elif typical >= Decimal(1).scaleb(places):
        text = "drop a zero" if size == 1 else f"drop {_COUNT_WORDS[size]} zeros"
    else:
        number = "one place" if size == 1 else f"{_COUNT_WORDS[size]} places"
        text = f"move the point {number} left"
    return HeadStep(text, factor, 1)


def find_head_rule(rate: Decimal, *, typical: Decimal) -> HeadRule | None:
    """The easiest rule within the tolerance, the closest one among equals, or None."""

    if not rate.is_finite() or rate <= 0:
        raise ValueError("A rule needs a positive rate.")
    best: tuple[int, int, Decimal, HeadRule] | None = None
    shifts = [_shift_step(places, typical) for places in range(-_MAX_SHIFT, _MAX_SHIFT + 1)]
    for parts in product(shifts, (_NOTHING, *_BIG_STEPS), (_NOTHING, *_SMALL_STEPS)):
        effort = sum(step.effort for step in parts)
        if effort > _MAX_EFFORT:
            continue
        rule = HeadRule(tuple(step for step in parts if step is not _NOTHING), rate)
        if abs(rule.error) > TOLERANCE:
            continue
        candidate = (effort, len(rule.steps), abs(rule.error), rule)
        if best is None or candidate[:3] < best[:3]:
            best = candidate
    return best[3] if best else None


def round_price(low: Decimal, high: Decimal, *, minor_units: int) -> Decimal:
    """An easy number inside a reviewed range, near its middle, to practise with."""

    middle = (low + high) / 2
    for digits in (1, 2, 3):
        exponent = max(middle.adjusted() - digits + 1, -minor_units)
        value = middle.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP)
        # One digit is easiest to hold, but only while it still describes the middle.
        if low <= value <= high and (digits > 1 or abs(value - middle) <= middle / 10):
            return value
    return low
