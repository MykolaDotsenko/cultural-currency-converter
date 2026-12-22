from __future__ import annotations

import pytest
from django.conf import settings
from django.core.management import call_command
from PIL import Image

from apps.countries.backdrops import BACKDROP_WIDTHS, COUNTRY_BACKDROPS, country_backdrop
from apps.countries.models import Country
from apps.countries.scene_presentation import build_country_scene_map, country_scene_component

_BACKDROP_ROOT = settings.BASE_DIR / "static" / "images" / "country-backdrops"
_MAX_BYTES = {640: 60_000, 1200: 170_000}


@pytest.mark.django_db
def test_every_seeded_country_has_a_landmark_photograph():
    call_command("seed_reference_data", verbosity=0)

    assert set(Country.objects.values_list("iso2", flat=True)) <= set(COUNTRY_BACKDROPS)


def test_backdrop_files_exist_with_expected_shape_and_weight():
    for backdrop in COUNTRY_BACKDROPS.values():
        for width in BACKDROP_WIDTHS:
            path = settings.BASE_DIR / "static" / backdrop.static_path(width)
            with Image.open(path) as image:
                assert image.format == "WEBP"
                assert image.size == (width, width * 3 // 4), path.name
            assert path.stat().st_size <= _MAX_BYTES[width], path.name


def test_no_unregistered_photograph_is_shipped():
    registered = {
        backdrop.static_path(width).rsplit("/", 1)[-1]
        for backdrop in COUNTRY_BACKDROPS.values()
        for width in BACKDROP_WIDTHS
    }

    assert {path.name for path in _BACKDROP_ROOT.glob("*.webp")} == registered


def test_every_photograph_is_credited_in_the_interface_and_in_the_credits_file():
    credits = (_BACKDROP_ROOT / "README.md").read_text(encoding="utf-8")

    for code, backdrop in COUNTRY_BACKDROPS.items():
        scene = country_scene_component(code)
        assert scene is not None
        assert backdrop.creator in scene["credit"]
        assert backdrop.licence in scene["credit"]
        assert scene["source_url"].startswith("https://commons.wikimedia.org/wiki/File:")
        assert backdrop.source_url in credits
        assert backdrop.licence.startswith(("CC BY", "CC0"))


def test_country_without_a_photograph_keeps_the_plain_atmosphere():
    assert country_backdrop("it") is None
    assert country_scene_component("IT") is None

    italy = build_country_scene_map()["IT"]
    assert italy["scene"] is None
    assert italy["atmosphere"]
