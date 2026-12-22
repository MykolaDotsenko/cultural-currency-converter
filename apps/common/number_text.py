from __future__ import annotations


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
