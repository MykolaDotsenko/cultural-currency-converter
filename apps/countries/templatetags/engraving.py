from __future__ import annotations

from functools import lru_cache
from itertools import count
from pathlib import Path

from django import template
from django.utils.safestring import SafeString, mark_safe

from apps.countries.engraving import VIEW_RADIUS, currency_engraving, wave_lines

register = template.Library()

# A page can hold several rosettes, and each one refers to its own lines by id.
_numbers = count(1)


def _context(code: str, placement: str) -> dict[str, object]:
    try:
        rosette = currency_engraving(str(code or ""))
    except ValueError:
        rosette = None
    return {
        "rosette": rosette,
        "placement": placement,
        "number": next(_numbers) % 100_000,
        "radius": VIEW_RADIUS,
        "size": VIEW_RADIUS * 2,
    }


@register.inclusion_tag("components/country/engraving.html")
def engraving(code: str, placement: str) -> dict[str, object]:
    """Draw the rosette of a currency. A missing or odd code simply draws nothing."""

    return _context(code, placement)


@register.inclusion_tag("components/country/engraving_petals.html")
def engraving_petals(code: str, placement: str) -> dict[str, object]:
    """The same rosette as one petal of each ring; plate-marks.ts turns the petals into lines."""

    return _context(code, placement)


@register.inclusion_tag("components/country/engraving_lines.html")
def engraving_lines(code: str, placement: str) -> dict[str, object]:
    """The same lines without their own SVG element, for a drawing that already is one."""

    return _context(code, placement)


@register.inclusion_tag("components/country/note_plate_lines.html")
def note_plate_lines(code: str) -> dict[str, object]:
    """The lines every note and coin of one currency is drawn from, once per page."""

    context = _context(code, "note")
    context["waves"] = [wave_lines(code, family) for family in range(3)]
    return context


@register.simple_tag
@lru_cache(maxsize=1)
def atlas_door() -> SafeString:
    """The map on the way to the atlas. Inside the page, it costs no request of its own."""

    path = Path(__file__).resolve().parents[1] / "data" / "atlas_door.svg"
    return mark_safe(path.read_text(encoding="utf-8"))
