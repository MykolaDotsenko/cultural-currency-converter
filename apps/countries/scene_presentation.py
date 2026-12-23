from __future__ import annotations

from datetime import date

from django.templatetags.static import static

from apps.countries.backdrops import BACKDROP_WIDTHS, COUNTRY_BACKDROPS, country_backdrop
from apps.countries.gallery import GALLERY_WIDTHS, CountryPhoto, country_gallery
from apps.countries.theme_profiles import COUNTRY_THEME_PROFILES


def country_scene_component(country_code: str) -> dict[str, str] | None:
    """Return the landmark photograph for one country, or None for the plain treatment."""

    backdrop = country_backdrop(country_code)
    if backdrop is None:
        return None
    sources = [(static(backdrop.static_path(width)), width) for width in BACKDROP_WIDTHS]
    return {
        "src": sources[-1][0],
        "srcset": ", ".join(f"{url} {width}w" for url, width in sources),
        "landmark": backdrop.landmark,
        "credit": backdrop.credit,
        "author_line": backdrop.author_line,
        "source_url": backdrop.source_url,
    }


def landmark_of_the_day(day: date) -> dict[str, str] | None:
    """Return a different landmark each day, the same one for everybody."""

    codes = sorted(COUNTRY_BACKDROPS)
    return country_scene_component(codes[day.toordinal() % len(codes)]) if codes else None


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
        "landmark": photo.title,
        "topic": photo.topic_label,
        "alt": photo.alt,
        "credit": f"{photo.title}: {photo.author_line}",
        "author_line": photo.author_line,
        "source_url": photo.source_url,
    }


def country_gallery_components(country_code: str) -> tuple[dict[str, str], ...]:
    """Describe the photographs that join the landmark in a country's guide."""

    return tuple(photo_component(photo) for photo in country_gallery(country_code))


def build_country_scene_map() -> dict[str, dict[str, object]]:
    """Describe every curated country so a picker choice can restyle its half immediately."""

    return {
        code: {
            "theme": profile.theme_key,
            "atmosphere": profile.atmosphere,
            "cue": profile.editorial_cues[0] if profile.editorial_cues else "",
            "scene": country_scene_component(code) if code in COUNTRY_BACKDROPS else None,
        }
        for code, profile in COUNTRY_THEME_PROFILES.items()
    }
