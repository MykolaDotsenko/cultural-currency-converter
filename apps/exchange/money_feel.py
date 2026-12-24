"""One minute of practice with real local prices: a head rule, three anchors, five guesses.

Everything is computed from reviewed prices and one dated rate. Answers live in the address of the
page and are stored nowhere.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.culture.models import TypicalPriceCategory
from apps.culture.services import TypicalPriceContext
from apps.exchange.head_rule import HeadRule, find_head_rule, round_price

_OPTION_FACTORS = (("1", "2.4", "5"), ("0.4", "1", "2.4"), ("0.2", "0.45", "1"))
_ANCHORS = (
    (TypicalPriceCategory.COFFEE, gettext_lazy("a coffee"), gettext_lazy("This coffee costs")),
    (TypicalPriceCategory.TRANSIT, gettext_lazy("a ride"), gettext_lazy("This ride costs")),
    (TypicalPriceCategory.CASUAL_MEAL, gettext_lazy("a meal out"), gettext_lazy("This meal costs")),
    (TypicalPriceCategory.BURGER, gettext_lazy("a Big Mac"), gettext_lazy("This Big Mac costs")),
    (
        TypicalPriceCategory.GROCERIES,
        gettext_lazy("a bag of groceries"),
        gettext_lazy("This bag of groceries costs"),
    ),
)
ANCHOR_COUNT = 3


@dataclass(frozen=True, slots=True)
class PriceAnchor:
    name: str
    question: str
    price: TypicalPriceContext
    local: Decimal
    home: Decimal | None
    # Another price from the same range, so a question never repeats an anchor shown beside it.
    practice: Decimal


@dataclass(frozen=True, slots=True)
class Guess:
    """One question. ``to_home`` is false for the single one asked the other way round."""

    prompt: str
    amount: Decimal
    answer: Decimal
    options: tuple[Decimal, ...]
    right: int
    to_home: bool
    price: TypicalPriceContext | None


@dataclass(frozen=True, slots=True)
class MoneyFeel:
    rule: HeadRule | None
    back_rule: HeadRule | None
    anchors: tuple[PriceAnchor, ...]
    guesses: tuple[Guess, ...]


def _short(value: Decimal, minor_units: int, digits: int = 2) -> Decimal:
    exponent = max(value.adjusted() - digits + 1, -min(minor_units, 1))
    return value.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP)


def _shape(*parts: object) -> int:
    return sha256(":".join(map(str, parts)).encode()).digest()[0] % 3


def _guess(
    prompt: str,
    amount: Decimal,
    answer: Decimal,
    *,
    minor_units: int,
    shape: int,
    to_home: bool,
    price: TypicalPriceContext | None,
) -> Guess | None:
    """A fair question has three clearly different answers; a tiny sum may not have them."""

    for candidate in (shape, 0):
        factors = _OPTION_FACTORS[candidate]
        options = tuple(_short(answer * Decimal(factor), minor_units) for factor in factors)
        if len(set(options)) == 3 and min(options) > 0:
            return Guess(prompt, amount, answer, options, factors.index("1"), to_home, price)
    return None


def price_anchors(
    prices: Mapping[str, TypicalPriceContext], *, units_per_home: Decimal | None
) -> tuple[PriceAnchor, ...]:
    anchors = []
    for category, name, question in _ANCHORS:
        price = prices.get(category)
        if price is None:
            continue
        low, high = price.amount_low, price.amount_high or price.amount_low
        minor_units = price.currency_minor_units
        local = round_price(low, high, minor_units=minor_units)
        practice = next(
            (
                other
                for start, end in ((local, high), (low, local), (low, (low + local) / 2))
                if (other := round_price(start, end, minor_units=minor_units)) != local
            ),
            local,
        )
        home = None if units_per_home is None else local / units_per_home
        anchors.append(PriceAnchor(name, question, price, local, home, practice))
    return tuple(anchors)


def head_rules(
    prices: Mapping[str, TypicalPriceContext], units_per_home: Decimal
) -> tuple[HeadRule | None, HeadRule | None]:
    """The rule for reading a local price, and the one for turning home money into theirs."""

    anchors = price_anchors(prices, units_per_home=units_per_home)
    typical = max((anchor.local for anchor in anchors), default=Decimal(1))
    return (
        find_head_rule(1 / units_per_home, typical=typical),
        find_head_rule(units_per_home, typical=typical / units_per_home),
    )


def build_money_feel(
    prices: Mapping[str, TypicalPriceContext],
    *,
    units_per_home: Decimal | None,
    home_minor_units: int,
    local_minor_units: int,
    pair_key: str,
) -> MoneyFeel:
    anchors = price_anchors(prices, units_per_home=units_per_home)
    if units_per_home is None or units_per_home == 1:
        return MoneyFeel(None, None, anchors[:ANCHOR_COUNT], ())

    rule, back_rule = head_rules(prices, units_per_home)
    guesses: list[Guess] = []
    for anchor in anchors:
        guess = _guess(
            anchor.question,
            anchor.practice,
            anchor.practice / units_per_home,
            minor_units=home_minor_units,
            shape=_shape(pair_key, anchor.name),
            to_home=True,
            price=anchor.price,
        )
        if guess is not None:
            guesses.append(guess)

    # One question the other way round, sized like a real purse rather than a single coffee.
    basis = max((anchor.home or Decimal(0) for anchor in anchors), default=Decimal(0))
    if basis > 0:
        amount = _short(basis * 2, home_minor_units, digits=1)
        back = _guess(
            _("You want to spend about"),
            amount,
            amount * units_per_home,
            minor_units=local_minor_units,
            shape=_shape(pair_key, "back"),
            to_home=False,
            price=None,
        )
        if back is not None:
            guesses.insert(min(3, len(guesses)), back)
    return MoneyFeel(rule, back_rule, anchors[:ANCHOR_COUNT], tuple(guesses))
