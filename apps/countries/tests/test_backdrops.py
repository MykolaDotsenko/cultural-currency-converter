from __future__ import annotations

from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.management import call_command
from PIL import Image

from apps.countries.backdrops import BACKDROP_WIDTHS, COUNTRY_BACKDROPS, country_backdrop
from apps.countries.models import City, Country
from apps.countries.scene_presentation import (
    build_country_scene_map,
    city_scene_component,
    country_scene_component,
)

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
        assert backdrop.licence.startswith(("CC BY", "CC0", "Public domain"))


def test_country_without_a_photograph_keeps_the_plain_atmosphere():
    assert country_backdrop("zz") is None
    assert country_scene_component("ZZ") is None

    with patch.dict(COUNTRY_BACKDROPS):
        del COUNTRY_BACKDROPS["IT"]
        italy = build_country_scene_map()["IT"]
    assert italy["scene"] is None
    assert italy["atmosphere"]


def test_scene_map_leaves_out_what_the_page_can_put_together():
    scenes = build_country_scene_map()

    for code in COUNTRY_BACKDROPS:
        assert set(scenes[code]) == {"theme", "scene"}
        sent, whole = scenes[code]["scene"], country_scene_component(code)
        assert "src" not in sent and "credit" not in sent
        # The two rules of country-scene.ts, which must give the same picture and the same credit.
        assert sent["srcset"].split(" ")[-2] == whole["src"]
        assert f"{sent['landmark']}: {sent['author_line']}" == whole["credit"]


@pytest.mark.django_db
def test_city_landmarks_name_a_real_city_of_that_country():
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)

    known = set(City.objects.values_list("country__iso2", "slug"))
    with_city = {
        (code, backdrop.city_slug)
        for code, backdrop in COUNTRY_BACKDROPS.items()
        if backdrop.city_slug
    }
    published = {pair for pair in with_city if pair in known}

    assert ("FR", "paris") in published
    for code, slug in with_city:
        assert city_scene_component(code, slug) == country_scene_component(code)


@pytest.mark.parametrize(
    ("country", "city"), [("JP", "nikko"), ("CH", "geneva"), ("PL", "lodz"), ("FR", "")]
)
def test_a_city_never_borrows_a_photograph_from_elsewhere(country, city):
    assert city_scene_component(country, city) is None


def test_a_city_away_from_the_landmark_shows_its_own_photograph():
    tokyo = city_scene_component("JP", "tokyo")

    assert tokyo is not None
    assert "Tokyo" in tokyo["landmark"]
    assert tokyo != country_scene_component("JP")
