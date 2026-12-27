from __future__ import annotations

import pytest
from django.conf import settings
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from PIL import Image

from apps.countries.backdrops import COUNTRY_BACKDROPS
from apps.countries.gallery import (
    COUNTRY_GALLERIES,
    GALLERY_WIDTHS,
    MINIMUM_PHOTOS_PER_COUNTRY,
    PhotoTopic,
    country_gallery,
)
from apps.countries.models import City, Country
from apps.countries.scene_presentation import (
    GUIDE_GALLERY_LIMIT,
    city_scene_component,
    photo_component,
)

_ROOT = settings.BASE_DIR / "static" / "images" / "country-gallery"
_MAX_BYTES = {480: 55_000, 960: 170_000}
_PHOTOS = [photo for photos in COUNTRY_GALLERIES.values() for photo in photos]


@pytest.mark.django_db
def test_every_seeded_country_has_at_least_five_photographs():
    call_command("seed_reference_data", verbosity=0)

    for code in Country.objects.values_list("iso2", flat=True):
        photos = (COUNTRY_BACKDROPS.get(code) is not None) + len(country_gallery(code))
        assert photos >= MINIMUM_PHOTOS_PER_COUNTRY, code


def test_a_country_set_covers_more_than_one_side_of_the_place():
    for code, photos in COUNTRY_GALLERIES.items():
        topics = {photo.topic for photo in photos}
        assert len(topics) >= 3, code
        assert PhotoTopic.CITY in topics, code
        assert len({photo.slug for photo in photos}) == len(photos), code
        landmark = COUNTRY_BACKDROPS[code]
        assert landmark.source_url not in {photo.source_url for photo in photos}, code


def test_gallery_files_exist_with_expected_shape_and_weight():
    for photo in _PHOTOS:
        for width in GALLERY_WIDTHS:
            path = settings.BASE_DIR / "static" / photo.static_path(width)
            with Image.open(path) as image:
                assert image.format == "WEBP"
                assert image.size == (width, width * 3 // 4), path.name
            assert path.stat().st_size <= _MAX_BYTES[width], path.name


def test_no_unregistered_gallery_photograph_is_shipped():
    registered = {
        photo.static_path(width).rsplit("/", 1)[-1] for photo in _PHOTOS for width in GALLERY_WIDTHS
    }

    assert {path.name for path in _ROOT.glob("*.webp")} == registered


def test_every_gallery_photograph_is_described_and_credited():
    credits = (_ROOT / "README.md").read_text(encoding="utf-8")

    for code in COUNTRY_GALLERIES:
        for photo in country_gallery(code):
            shown = photo_component(photo)
            assert photo.licence.startswith(("CC BY", "CC0", "Public domain")), photo.slug
            assert photo.creator and photo.creator in shown["author_line"]
            assert photo.licence in shown["author_line"]
            assert len(photo.alt) >= 15 and photo.alt != photo.title, photo.slug
            assert photo.source_url in credits, photo.slug


@pytest.mark.django_db
def test_city_photographs_name_a_real_city_guide():
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)
    known = set(City.objects.values_list("country__iso2", "slug"))

    in_guides = {(photo.country_code, photo.city_slug) for photo in _PHOTOS if photo.city_slug}

    assert in_guides
    assert in_guides <= known
    for code, slug in in_guides:
        scene = city_scene_component(code, slug)
        assert scene is not None


@pytest.mark.django_db
@override_settings(VITE_DEV_SERVER_ENABLED=True)
def test_country_guide_shows_the_photographs_with_text_and_credit(client):
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)

    html = client.get(reverse("country_money_profile", args=["JP"])).content.decode()

    assert "Japan, beyond the postcard" in html
    assert html.count('class="qa-country-photo" data-landmark-deferred') == GUIDE_GALLERY_LIMIT
    for photo in country_gallery("JP")[:GUIDE_GALLERY_LIMIT]:
        assert photo.title in html
        assert photo.source_url in html
    assert html.index("country-guide-map-title") < html.index("country-gallery-title")
    # People open a guide for prices and paying; the photographs come after them.
    for section in ("country-profile-prices-title", "country-profile-payment-title"):
        assert html.index(section) < html.index("country-gallery-title")
