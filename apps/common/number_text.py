from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from apps.common.language import page_language

_PLAIN_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _local_point(text: str) -> str:
    """Ukrainian writes 12,50 where English writes 12.50."""

    return text.replace(".", ",") if page_language() == "uk" else text


def group_thousands(text: str) -> str:
    """Write a plain number the way the page's language does.

    Thousands get a no-break space once a number has five integer digits: a space is never
    mistaken for a decimal separator, and the amount fields accept it back. Anything that is not
    a plain decimal number is returned unchanged.
    """

    if not text.isascii() or not _PLAIN_NUMBER.fullmatch(text):
        return text
    integer, separator, fraction = text.partition(".")
    sign = "-" if integer.startswith("-") else ""
    digits = integer.removeprefix("-")
    if len(digits) >= 5:
        digits = f"{int(digits):,}".replace(",", "\u00a0")
    return _local_point(sign + digits + separator + fraction)


def bare_amount(value: Decimal) -> str:
    """The amount for an address or a field that a program reads: the same in every language."""

    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    integer, _, fraction = text.partition(".")
    return f"{integer}.{fraction}0" if len(fraction) == 1 else text


def plain_amount(value: Decimal) -> str:
    """Write a stored amount as people do: "100", "100.50", never "100.500000000000"."""

    return group_thousands(bare_amount(value))


def money_text(value: Decimal, *, minor_units: int) -> str:
    """A calculated sum with the coins of its currency: "108.40", and "108" when there are none.

    A half goes up, as in the calculation itself, so one sum never reads two ways.
    """

    rounded = value.quantize(Decimal(1).scaleb(-minor_units), rounding=ROUND_HALF_UP)
    places = 0 if rounded == rounded.to_integral_value() else minor_units
    return group_thousands(f"{rounded:.{places}f}")


def money_range_text(low: Decimal, high: Decimal | None, *, minor_units: int) -> str:
    """ "140–350", or "9.50–12.00" when either end has coins; one number when both are the same."""

    ends = [low] if high is None or high == low else [low, high]
    coin = Decimal(1).scaleb(-minor_units)
    rounded = [end.quantize(coin, rounding=ROUND_HALF_UP) for end in ends]
    places = 0 if all(end == end.to_integral_value() for end in rounded) else minor_units
    return "\u2013".join(group_thousands(f"{end:.{places}f}") for end in rounded)


def shorten_rate(value: Decimal) -> str:
    """Show an exchange rate with at most six significant digits.

    A rate derived from two others can carry two dozen decimals that nobody can use.
    """

    if not value:
        return "0"
    # Whole digits always stay: a large rate loses only its decimals.
    places = max(0, 5 - value.adjusted())
    text = format(round(value, places), "f")
    return _local_point(text.rstrip("0").rstrip(".") if "." in text else text)


def lost_in_rounding(given: Decimal, result: Decimal) -> str:
    """The smallest coin when a real sum rounds to nothing, for example "0.01"; else ""."""

    if result or not given:
        return ""
    exponent = result.as_tuple().exponent
    places = -exponent if isinstance(exponent, int) else 0
    return group_thousands(format(Decimal(1).scaleb(-places), "f"))
