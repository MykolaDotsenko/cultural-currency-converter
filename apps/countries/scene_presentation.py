from __future__ import annotations

from datetime import date

from django.templatetags.static import static

from apps.common.data_text import local_text
from apps.countries.backdrops import (
    BACKDROP_WIDTHS,
    COUNTRY_BACKDROPS,
    country_backdrop,
)
from apps.countries.gallery import GALLERY_WIDTHS, CountryPhoto, country_gallery
from apps.countries.theme_profiles import COUNTRY_THEME_PROFILES

GUIDE_GALLERY_LIMIT = 5


def country_scene_component(country_code: str) -> dict[str, str] | None:
    """Return the landmark photograph for one country, or None for the plain treatment."""

    backdrop = country_backdrop(country_code)
    if backdrop is None:
        return None
    sources = [(static(backdrop.static_path(width)), width) for width in BACKDROP_WIDTHS]
    return {
        "src": sources[-1][0],
        "srcset": ", ".join(f"{url} {width}w" for url, width in sources),
        "landmark": local_text(backdrop.landmark),
        "credit": f"{local_text(backdrop.landmark)}: {backdrop.author_line}",
        "author_line": backdrop.author_line,
        "source_url": backdrop.source_url,
    }


def landmark_of_the_day(day: date) -> dict[str, str] | None:
    """Return a different landmark each day, the same one for everybody."""

    codes = sorted(COUNTRY_BACKDROPS)
    return country_scene_component(codes[day.toordinal() % len(codes)]) if codes else None


def landmarks_of_the_day(day: date, count: int) -> list[dict[str, str]]:
    """Several different landmarks for one day, taken from all over the list."""

    codes = sorted(COUNTRY_BACKDROPS)
    step = max(1, len(codes) // count)
    chosen = (codes[(day.toordinal() + index * step) % len(codes)] for index in range(count))
    return [scene for code in chosen if (scene := country_scene_component(code)) is not None]


def city_scene_component(country_code: str, city_slug: str) -> dict[str, str] | None:
    """Return a photograph taken in this very city: the landmark, or one from the gallery."""

    if not city_slug:
        return None
    backdrop = country_backdrop(country_code)
    if backdrop is not None and backdrop.city_slug == city_slug:
        return country_scene_component(country_code)
    photo = next(
        (photo for photo in country_gallery(country_code) if photo.city_slug == city_slug), None
    )
    return photo_component(photo) if photo is not None else None


def place_scene_component(country_code: str, city_slug: str) -> dict[str, str] | None:
    """Return one photograph for a place, so a form and its result show the same one."""

    return city_scene_component(country_code, city_slug) or country_scene_component(country_code)


def photo_component(photo: CountryPhoto) -> dict[str, str]:
    sources = [(static(photo.static_path(width)), width) for width in GALLERY_WIDTHS]
    return {
        "src": sources[-1][0],
        "srcset": ", ".join(f"{url} {width}w" for url, width in sources),
        "landmark": local_text(photo.title),
        "topic": local_text(photo.topic_label),
        "alt": local_text(photo.alt),
        "credit": f"{local_text(photo.title)}: {photo.author_line}",
        "author_line": photo.author_line,
        "source_url": photo.source_url,
    }


def country_gallery_components(country_code: str) -> tuple[dict[str, str], ...]:
    """Describe the photographs that join the landmark in a country's guide.

    The page spread is drawn for at most five. Rows after them open only the guide of their city.
    """

    shown = country_gallery(country_code)[:GUIDE_GALLERY_LIMIT]
    return tuple(photo_component(photo) for photo in shown)


def build_country_scene_map() -> dict[str, dict[str, object]]:
    """Describe every curated country so a picker choice can restyle its half immediately."""

    scenes: dict[str, dict[str, object]] = {}
    for code, profile in COUNTRY_THEME_PROFILES.items():
        photo = country_scene_component(code)
        scenes[code] = {"theme": profile.theme_key, "scene": photo}
        if photo is not None:
            # The page puts these two together from the rest, and there are thirty places.
            del photo["src"], photo["credit"]
        else:
            # Only a place without a photograph is described in words.
            cues = profile.editorial_cues
            scenes[code]["atmosphere"] = local_text(profile.atmosphere)
            scenes[code]["cue"] = local_text(cues[0]) if cues else ""
    return scenes
