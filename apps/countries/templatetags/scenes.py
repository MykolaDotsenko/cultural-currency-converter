from __future__ import annotations

from django import template
from django.utils import timezone

from apps.countries import scene_presentation

register = template.Library()


@register.simple_tag
def landmark_of_the_day() -> dict[str, str] | None:
    """Today's photograph, for a page that is about no place in particular."""

    return scene_presentation.landmark_of_the_day(timezone.localdate())
