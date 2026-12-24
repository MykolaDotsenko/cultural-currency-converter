from django import template

from apps.common import country_text

register = template.Library()


@register.filter
def in_sentence(name: object) -> str:
    """Add the article some country names need inside a sentence."""

    return country_text.country_in_sentence(str(name or ""))


@register.filter
def local_name(name: object) -> str:
    """A name on its own, in the reader's language."""

    return country_text.local_name(str(name or ""))


@register.filter
def in_place(name: object) -> str:
    """ "in Tokyo" as two words that belong together."""

    return country_text.in_place(str(name or ""))


@register.filter
def of_place(name: object) -> str:
    """The form after "of", "from" and "to"."""

    return country_text.of_place(str(name or ""))
