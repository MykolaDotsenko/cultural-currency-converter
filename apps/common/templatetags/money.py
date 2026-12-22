from __future__ import annotations

from django import template

from apps.common.number_text import group_thousands

register = template.Library()


@register.filter
def grouped(value: object) -> str:
    """Display an already formatted amount with readable thousands."""

    return group_thousands(str(value))
