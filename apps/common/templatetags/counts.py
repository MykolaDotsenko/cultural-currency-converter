from collections.abc import Callable

from django import template

from apps.common import counts

register = template.Library()


def _filter(words: Callable[[int], str]) -> Callable[[object], object]:
    def text(value: object) -> object:
        # A missing number stays missing, as with every other filter.
        return words(value) if isinstance(value, int) else value

    return text


@register.filter
def unbroken_range(text: object) -> str:
    """Keep "28–30" on one line: a word joiner on each side of the dash allows no break there."""

    return str(text).replace("\u2013", "\u2060\u2013\u2060")


for _name in (
    "days_text",
    "travelers_text",
    "people_text",
    "countries_text",
    "cities_text",
    "places_text",
    "prices_text",
    "figures_text",
    "sources_text",
    "examples_text",
):
    register.filter(_name, _filter(getattr(counts, _name)))
