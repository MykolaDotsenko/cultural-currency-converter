from django import template

register = template.Library()


@register.filter
def among(name: object, names: str) -> bool:
    """Whether a page is one of these. Plain ``in`` would find "profile" in a longer name."""

    return str(name) in names.split()
