from __future__ import annotations

from django.templatetags.static import static

from apps.countries.backdrops import BACKDROP_WIDTHS, COUNTRY_BACKDROPS, country_backdrop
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
        "source_url": backdrop.source_url,
    }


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
