from __future__ import annotations

import re
from math import cos, hypot, radians, sin
from pathlib import Path

import pytest
from django.conf import settings
from django.template import Context, Template

from apps.countries.engraving import VIEW_RADIUS, currency_engraving
from apps.countries.theme_profiles import COUNTRY_THEME_PROFILES

CODES = ("EUR", "JPY", "USD", "GBP", "PLN", "CHF", "SEK", "NOK", "DKK", "AUD", "FIM", "DEM")


def _render(source: str) -> str:
    return Template("{% load engraving %}" + source).render(Context())


def test_engraving_is_stable_and_ignores_case_and_spaces():
    assert currency_engraving(" jpy ") == currency_engraving("JPY")
    assert currency_engraving("JPY").code == "JPY"


def test_each_currency_has_its_own_engraving():
    drawings = {tuple(ring.path for ring in currency_engraving(code).rings) for code in CODES}

    assert len(drawings) == len(CODES)


@pytest.mark.parametrize("code", ["", "EU", "EURO", "E1R", "ЄВР"])
def test_engraving_rejects_anything_but_a_currency_code(code):
    with pytest.raises(ValueError):
        currency_engraving(code)


def test_engraving_stays_inside_its_view():
    for code in CODES:
        for ring in currency_engraving(code).rings:
            start = re.match(r"M(-?\d+) (-?\d+)", ring.path)
            assert start is not None
            x, y = map(int, start.groups())
            for step in re.findall(r"q(-?\d+) (-?\d+) (-?\d+) (-?\d+)", ring.path):
                control_x, control_y, move_x, move_y = map(int, step)
                assert max(abs(x + control_x), abs(y + control_y)) <= VIEW_RADIUS
                x, y = x + move_x, y + move_y


def test_engraving_is_decorative_small_and_has_unique_ids():
    html = _render('{% engraving "JPY" "note" %}{% engraving "JPY" "guide" %}')

    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids)) == 6
    assert set(re.findall(r'href="#([^"]+)"', html)) == set(ids)
    assert html.count('aria-hidden="true"') == 2
    assert "style=" not in html
    assert len(html) < 20_000


def test_the_petal_of_a_ring_turns_into_the_next_lobe_of_the_same_curve():
    for code in CODES:
        for ring in currency_engraving(code).rings:
            assert ring.path.startswith(ring.petal + "q")
            lobes = ring.petals // len(ring.angles)
            assert ring.path.count("q") == lobes * ring.petal.count("q")

            x, y = map(int, re.findall(r"-?\d+", ring.petal)[:2])
            turn = radians(360 / lobes)
            expected = (x * cos(turn) - y * sin(turn), x * sin(turn) + y * cos(turn))
            for step in re.findall(r"q-?\d+ -?\d+ (-?\d+) (-?\d+)", ring.petal):
                x, y = x + int(step[0]), y + int(step[1])
            # Every point is a whole number, so a lobe may end a hair away from the true place.
            assert hypot(x - expected[0], y - expected[1]) < 2


def test_a_plate_gets_only_the_petals_of_its_mark():
    html = _render('{% engraving_petals "JPY" "plate" %}')

    assert html.count("data-petal=") == len(currency_engraving("JPY").rings)
    assert 'data-engraving="JPY"' in html
    assert 'aria-hidden="true"' in html
    assert " id=" not in html
    assert len(html) < 2_000


def test_unknown_currency_draws_nothing():
    drawings = '{% engraving "" "note" %}{% engraving_lines "12" "share" %}'
    assert _render(drawings + '{% engraving_petals "" "plate" %}').strip() == ""


def _luminance(color: str) -> float:
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def test_result_plate_ink_keeps_strong_contrast_and_matches_the_stylesheet():
    css = (Path(settings.BASE_DIR) / "frontend/src/styles/engraved.css").read_text()
    text_colors = {
        match.group(1)
        for match in re.finditer(
            r"--(?:qa-note-ink|color-muted|color-tertiary|qa-accent-metal): (#[0-9a-f]{6});", css
        )
    }
    assert len(text_colors) == 3

    for code, profile in COUNTRY_THEME_PROFILES.items():
        rule = f'[data-country-theme="{code.lower()}"] {{\n  --qa-note: {profile.note_hex.lower()};'
        assert rule in css
        for color in text_colors:
            ratio = (_luminance(color) + 0.05) / (_luminance(profile.note_hex) + 0.05)
            assert ratio >= 7, (code, color, round(ratio, 2))


def test_two_drawings_of_one_currency_never_share_an_id():
    page = _render("{% engraving 'EUR' 'note' %}{% engraving 'EUR' 'note' %}")
    ids = re.findall(r' id="([^"]+)"', page)

    assert ids
    assert len(ids) == len(set(ids))
