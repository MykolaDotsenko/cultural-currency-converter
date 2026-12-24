from __future__ import annotations

from decimal import Decimal

from django import template

from apps.common.number_text import group_thousands, plain_amount, shorten_rate

register = template.Library()


@register.filter
def grouped(value: object) -> str:
    """Display an already formatted amount with readable thousands."""

    return group_thousands(str(value))


@register.filter
def amount(value: Decimal | None) -> str:
    """A stored amount without the zeros of its database column."""

    return "" if value is None else plain_amount(value)


@register.filter
def short_rate(value: Decimal) -> str:
    """An exchange rate people can read; the exact one belongs in the details."""

    return shorten_rate(value)


@register.filter
def exact_rate(value: Decimal) -> str:
    """Every stored digit of a rate, without the zeros that only pad the column."""

    text = format(value, "f")
    return group_thousands(text.rstrip("0").rstrip(".") if "." in text else text)
