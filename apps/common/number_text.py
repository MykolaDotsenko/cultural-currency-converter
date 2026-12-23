from __future__ import annotations

from decimal import Decimal


def group_thousands(text: str) -> str:
    """Separate thousands with a no-break space once a plain number has five integer digits.

    A space is never mistaken for a decimal separator, and the amount fields accept it back.
    Anything that is not a plain decimal number is returned unchanged.
    """

    integer, separator, fraction = text.partition(".")
    sign = "-" if integer.startswith("-") else ""
    digits = integer.removeprefix("-")
    if not (digits.isascii() and digits.isdigit()) or len(digits) < 5:
        return text
    return sign + f"{int(digits):,}".replace(",", "\u00a0") + separator + fraction


def plain_amount(value: Decimal) -> str:
    """Write a stored amount as people do: "100", "100.50", never "100.500000000000"."""

    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    integer, _, fraction = text.partition(".")
    if len(fraction) == 1:
        text = f"{integer}.{fraction}0"
    return group_thousands(text)


def shorten_rate(value: Decimal) -> str:
    """Show an exchange rate with at most six significant digits.

    A rate derived from two others can carry two dozen decimals that nobody can use.
    """

    if not value:
        return "0"
    # Whole digits always stay: a large rate loses only its decimals.
    places = max(0, 5 - value.adjusted())
    text = format(round(value, places), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text
