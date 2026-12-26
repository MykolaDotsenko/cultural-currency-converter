from __future__ import annotations

import re
from itertools import product
from pathlib import Path

import pytest
from django.test import override_settings
from django.urls import reverse

from apps.countries.theme_profiles import COUNTRY_THEME_PROFILES

STYLES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "styles"
TOKENS = (STYLES / "tokens.css").read_text(encoding="utf-8")
SHELL = (STYLES / "shell.css").read_text(encoding="utf-8")
Colour = tuple[float, float, float]


def _rgb(value: str) -> Colour:
    digits = value.lstrip("#")
    digits = "".join(c * 2 for c in digits) if len(digits) == 3 else digits
    return tuple(int(digits[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _contrast(first: Colour, second: Colour) -> float:
    light, dark = sorted(
        (
            sum(w * _linear(c) for w, c in zip((0.2126, 0.7152, 0.0722), colour, strict=True))
            for colour in (first, second)
        ),
        reverse=True,
    )
    return (light + 0.05) / (dark + 0.05)


def _to_oklab(colour: Colour) -> Colour:
    r, g, b = (_linear(c) for c in colour)
    long = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    medium = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    short = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (
        0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short,
        1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short,
        0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short,
    )


def _from_oklab(colour: Colour) -> Colour:
    lightness, a, b = colour
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    linear = (
        4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short,
    )
    return tuple(  # type: ignore[return-value]
        12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        for c in (min(1.0, max(0.0, c)) for c in linear)
    )


def _mix(first: Colour, share: float, second: Colour) -> Colour:
    pairs = zip(_to_oklab(first), _to_oklab(second), strict=True)
    return _from_oklab(tuple(share * a + (1 - share) * b for a, b in pairs))  # type: ignore[arg-type]


def _token(name: str, theme: str) -> Colour:
    pair = re.search(rf"--{name}: light-dark\((#\w+), (#\w+)\);", TOKENS)
    assert pair, f"--{name} needs a colour for each theme"
    return _rgb(pair[1 if theme == "light" else 2])


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_words_and_controls_stay_readable_in_both_themes(theme):
    papers = ("color-canvas", "color-surface", "color-surface-soft")
    for name, paper in product(("ink", "muted", "tertiary", "brand", "danger"), papers):
        contrast = _contrast(_token(f"color-{name}", theme), _token(paper, theme))
        assert contrast >= 4.5, f"{theme}: {name} on {paper} is {contrast:.2f}"

    for words, field in (
        ("color-inverse", "color-brand"),
        ("color-inverse", "color-brand-hover"),
        ("color-brand", "color-brand-soft"),
        ("color-warning", "color-warning-soft"),
        ("color-danger", "color-danger-soft"),
        ("color-history", "color-history-soft"),
        ("qa-accent-metal", "color-surface"),
    ):
        contrast = _contrast(_token(words, theme), _token(field, theme))
        assert contrast >= 4.5, f"{theme}: {words} on {field} is {contrast:.2f}"


@pytest.mark.parametrize("code", sorted(COUNTRY_THEME_PROFILES))
def test_every_country_tone_is_readable_at_night(code):
    profile = COUNTRY_THEME_PROFILES[code]
    rule = re.search(
        rf'\[data-country-theme="{code.lower()}"\] {{\s*'
        r"--qa-tone: (#\w+);\s*--qa-tone-soft: (#\w+);",
        SHELL,
    )
    assert rule and rule[1].lower() == profile.accent_hex.lower()
    accent_share, soft_share = (
        int(share) / 100
        for share in re.findall(r"color-mix\(in oklab, var\(--qa-tone, [^%]+\)\) (\d+)%", SHELL)
    )
    tone = _rgb(profile.accent_hex)
    surface = _token("color-surface", "dark")
    accent = _mix(tone, accent_share, _rgb("#fff"))
    soft = _mix(tone, soft_share, surface)

    assert _contrast(accent, surface) >= 4.5
    assert _contrast(_token("color-ink", "dark"), soft) >= 7
    assert _contrast(_token("color-muted", "dark"), soft) >= 4.5


def _blend(first: Colour, share: float, second: Colour) -> Colour:
    return tuple(share * a + (1 - share) * b for a, b in zip(first, second, strict=True))  # type: ignore[return-value]


@pytest.mark.parametrize("code", sorted(COUNTRY_THEME_PROFILES))
def test_a_sum_in_the_ink_of_its_country_is_readable_on_its_plate(code):
    """The converter writes each sum in the ink of its country, by day and at night."""

    scene = (STYLES / "country-scene.css").read_text(encoding="utf-8")
    ink = re.search(
        r"--ink: light-dark\(\s*var\(--qa-note, [^)]+\)\),\s*"
        r"color-mix\(in srgb, var\(--qa-note, #\w+\) (\d+)%, (#\w+)\)",
        scene,
    )
    plate = re.search(
        r"background: color-mix\(in srgb, var\(--qa-context-soft\) (\d+)%, var\(--color-surface\)\)",
        scene,
    )
    assert ink and plate, "the ink or the plate of the converter is written another way now"
    profile = COUNTRY_THEME_PROFILES[code]
    note, tint = _rgb(profile.note_hex), int(plate[1]) / 100

    by_day = _blend(_rgb(profile.soft_hex), tint, _token("color-surface", "light"))
    assert _contrast(note, by_day) >= 7

    night = _token("color-surface", "dark")
    at_night = _blend(_mix(_rgb(profile.accent_hex), 0.3, night), tint, night)
    assert _contrast(_blend(note, int(ink[1]) / 100, _rgb(ink[2])), at_night) >= 7


@override_settings(VITE_DEV_SERVER_ENABLED=True)
def test_the_device_decides_until_somebody_chooses(client, db):
    page = client.get(reverse("explore")).content.decode()

    assert "data-theme=" not in page
    assert '<meta name="color-scheme" content="light dark">' in page

    answer = client.post(reverse("appearance"), {"theme": "dark", "next": "/explore/?q=1"})
    assert (answer.status_code, answer.url) == (302, "/explore/?q=1")
    assert answer.cookies["theme"]["samesite"] == "Lax"

    page = client.get(reverse("explore")).content.decode()
    assert 'data-theme="dark"' in page
    assert '<meta name="color-scheme" content="dark">' in page

    client.post(reverse("appearance"), {"theme": "auto", "next": "/explore/"})
    assert "data-theme=" not in client.get(reverse("explore")).content.decode()


@override_settings(VITE_DEV_SERVER_ENABLED=True)
def test_an_unknown_theme_or_a_foreign_return_address_is_ignored(client, db):
    client.cookies["theme"] = '"><script>'
    assert "data-theme=" not in client.get(reverse("explore")).content.decode()

    for target in ("https://example.org/", "//example.org", ""):
        answer = client.post(reverse("appearance"), {"theme": "light", "next": target})
        assert answer.url == "/"
    assert client.get(reverse("appearance")).status_code == 405
