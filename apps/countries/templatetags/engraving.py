from __future__ import annotations

from django import template

from apps.countries.engraving import VIEW_RADIUS, currency_engraving

register = template.Library()


def _context(code: str, placement: str) -> dict[str, object]:
    try:
        rosette = currency_engraving(str(code or ""))
    except ValueError:
        rosette = None
    return {
        "rosette": rosette,
        "placement": placement,
        "radius": VIEW_RADIUS,
        "size": VIEW_RADIUS * 2,
    }


@register.inclusion_tag("components/country/engraving.html")
def engraving(code: str, placement: str) -> dict[str, object]:
    """Draw the rosette of a currency. A missing or odd code simply draws nothing."""

    return _context(code, placement)


@register.inclusion_tag("components/country/engraving_lines.html")
def engraving_lines(code: str, placement: str) -> dict[str, object]:
    """The same lines without their own SVG element, for a drawing that already is one."""

    return _context(code, placement)
