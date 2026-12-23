from django import template

from apps.common.country_text import country_in_sentence

register = template.Library()


@register.filter
def in_sentence(name: object) -> str:
    """Add the article some country names need inside a sentence."""

    return country_in_sentence(str(name or ""))
