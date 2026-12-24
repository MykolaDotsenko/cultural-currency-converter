"""Find the simplest sum a person can do in the head to read foreign prices.

A rule is chosen by code from a dated reference rate and a short list of steps. The easiest rule
within the tolerance wins, and its real error is always known. It is a reading aid, never an
exact conversion.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from itertools import product

from django.utils.translation import gettext_lazy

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
    HeadStep(gettext_lazy("halve it"), Decimal(1) / 2, 1),
    HeadStep(gettext_lazy("double it"), Decimal(2), 1),
    HeadStep(gettext_lazy("triple it"), Decimal(3), 2),
    HeadStep(gettext_lazy("take a third"), Decimal(1) / 3, 2),
    HeadStep(gettext_lazy("halve it twice"), Decimal(1) / 4, 2),
    HeadStep(gettext_lazy("double it twice"), Decimal(4), 2),
)
_SMALL_STEPS = (
    HeadStep(gettext_lazy("add half"), Decimal("1.5"), 2),
    HeadStep(gettext_lazy("add a tenth"), Decimal("1.1"), 2),
    HeadStep(gettext_lazy("take away a tenth"), Decimal("0.9"), 2),
    HeadStep(gettext_lazy("add a quarter"), Decimal("1.25"), 3),
    HeadStep(gettext_lazy("take away a quarter"), Decimal("0.75"), 3),
    HeadStep(gettext_lazy("add a fifth"), Decimal("1.2"), 3),
    HeadStep(gettext_lazy("take away a fifth"), Decimal("0.8"), 3),
    HeadStep(gettext_lazy("add a third"), Decimal(4) / 3, 3),
    HeadStep(gettext_lazy("take away a third"), Decimal(2) / 3, 3),
    HeadStep(gettext_lazy("take away a sixth"), Decimal(5) / 6, 4),
    HeadStep(gettext_lazy("take away three tenths"), Decimal("0.7"), 4),
    HeadStep(gettext_lazy("add four tenths"), Decimal("1.4"), 4),
)
_ADD_ZEROS = (
    gettext_lazy("add a zero"),
    gettext_lazy("add two zeros"),
    gettext_lazy("add three zeros"),
    gettext_lazy("add four zeros"),
    gettext_lazy("add five zeros"),
    gettext_lazy("add six zeros"),
    gettext_lazy("add seven zeros"),
)
_DROP_ZEROS = (
    gettext_lazy("drop a zero"),
    gettext_lazy("drop two zeros"),
    gettext_lazy("drop three zeros"),
    gettext_lazy("drop four zeros"),
    gettext_lazy("drop five zeros"),
    gettext_lazy("drop six zeros"),
    gettext_lazy("drop seven zeros"),
)
_MOVE_LEFT = (
    gettext_lazy("move the point one place left"),
    gettext_lazy("move the point two places left"),
    gettext_lazy("move the point three places left"),
    gettext_lazy("move the point four places left"),
    gettext_lazy("move the point five places left"),
    gettext_lazy("move the point six places left"),
    gettext_lazy("move the point seven places left"),
)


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
    if places < 0:
        words = _ADD_ZEROS
    elif typical >= Decimal(1).scaleb(places):
        words = _DROP_ZEROS
    else:
        words = _MOVE_LEFT
    text = words[abs(places) - 1]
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
