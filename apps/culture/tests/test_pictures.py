"""The collection of pictures: every file, fact, source and licence, and the pages that show them."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from PIL import Image

from apps.countries.backdrops import COUNTRY_BACKDROPS
from apps.culture.pictures import (
    KINDS,
    PICTURE_WIDTHS,
    Picture,
    all_pictures,
    by_time,
    country_pictures,
    neighbours,
    picture_of_the_day,
    pictures_for_today,
    pictures_of,
)
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401

FOLDER = Path(settings.BASE_DIR) / "static/images/pictures"
ALL = all_pictures()


@pytest.fixture
def _countries(db: None) -> None:
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)


@pytest.mark.parametrize("picture", ALL, ids=lambda picture: picture.slug)
def test_each_picture_is_complete_and_free_to_use(picture: Picture) -> None:
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", picture.slug)
    assert picture.kind in KINDS
    assert picture.licence.startswith(("CC BY", "CC0", "Public domain"))
    assert "NC" not in picture.licence and "ND" not in picture.licence
    assert picture.creator and picture.commons_file
    # What a person who cannot see it hears is more than the title.
    assert len(picture.alt) >= 15 and picture.alt != picture.title
    # A fact is read beside the picture, so it stays short, and it always has its source.
    assert 40 <= len(picture.fact) <= 230
    assert picture.source_name and picture.source_url.startswith("https://")
    assert picture.quote
    assert picture.quote not in picture.fact
    assert (picture.kind == "landmark") == (picture.year == 0) == (not picture.when)


@pytest.mark.parametrize("picture", ALL, ids=lambda picture: picture.slug)
def test_each_file_has_the_size_the_page_promises(picture: Picture) -> None:
    limits = dict(zip(PICTURE_WIDTHS, (75_000, 210_000), strict=True))
    for width, limit in limits.items():
        path = finders.find(f"images/pictures/{picture.slug}-{width}.webp")
        assert path is not None
        assert Path(path).stat().st_size <= limit
        with Image.open(path) as image:
            assert image.format == "WEBP"
            assert image.width == min(width, picture.width)
            assert abs(image.height / image.width - picture.height / picture.width) < 0.01


def test_every_file_is_in_the_collection_and_credited() -> None:
    expected = {f"{item.slug}-{width}.webp" for item in ALL for width in PICTURE_WIDTHS}
    assert {path.name for path in FOLDER.iterdir()} == expected | {"README.md"}
    credits = (FOLDER / "README.md").read_text(encoding="utf-8")
    assert all(f"| `{item.slug}` |" in credits and item.file_page in credits for item in ALL)
    assert len({item.slug for item in ALL}) == len({item.commons_file for item in ALL}) == len(ALL)


def test_every_country_has_money_and_two_places() -> None:
    codes = set(COUNTRY_BACKDROPS)
    assert {item.country_code for item in ALL} <= codes | {""}
    for code in codes:
        found = pictures_of(country=code)
        assert sum(item.kind == "landmark" for item in found) >= 2, code
        assert any(item.kind != "landmark" for item in found), code
        # The windows show money before places.
        assert country_pictures(code, limit=1)[0].kind != "landmark"


def test_times_hold_every_picture_once_and_in_order() -> None:
    notes = pictures_of(kind="note")
    grouped = [item for _, items in by_time(notes) for item in items]
    assert grouped == list(notes)
    assert [item.year for item in notes] == sorted(item.year for item in notes)


def test_the_picture_of_the_day_walks_through_all_the_money() -> None:
    money = {item.slug for item in ALL if item.kind != "landmark"}
    start = date(2026, 12, 26)
    seen = [picture_of_the_day(start + timedelta(days=day)).slug for day in range(len(money))]
    assert set(seen) == money
    today = pictures_for_today(start, 5)
    assert today[0] == picture_of_the_day(start)
    assert len({item.slug for item in today}) == 5


def test_neighbours_go_round_in_a_circle() -> None:
    group = pictures_of(kind="note")
    assert neighbours(group[0]) == (group[-1], group[1])
    assert neighbours(group[-1]) == (group[-2], group[0])


@pytest.mark.django_db
@pytest.mark.usefixtures("_assets", "_countries")
def test_the_first_page_gives_a_taste_of_every_kind(client: Client) -> None:
    response = client.get(reverse("pictures"))
    page = response.content.decode()
    assert response.status_code == 200
    assert "Picture of the day" in page
    for kind, label in KINDS.items():
        assert f"?show={kind}" in page and label in page
    # Nothing stands twice in a row of one kind.
    shown = re.findall(r'<a href="/pictures/([a-z0-9-]+)/">', page)
    assert len(shown) == len(set(shown)) > 0
    # The large picture is asked for at once, the others wait until somebody scrolls to them.
    assert page.count('fetchpriority="high"') == 1
    assert page.count('loading="lazy"') == page.count('class="qa-picture-card"')


@pytest.mark.django_db
@pytest.mark.usefixtures("_assets", "_countries")
def test_a_kind_and_a_country_show_everything_that_fits(client: Client) -> None:
    notes = client.get(reverse("pictures"), {"show": "note"}).content.decode()
    assert notes.count('class="qa-picture-card"') == len(pictures_of(kind="note"))
    places = client.get(reverse("pictures"), {"show": "landmark"}).content.decode()
    assert places.count('class="qa-picture-card"') == len(pictures_of(kind="landmark"))
    # A country is shown as a whole, whatever kind stood in the address.
    germany = client.get(reverse("pictures"), {"country": "de", "show": "note"}).content.decode()
    assert germany.count('class="qa-picture-card"') == len(pictures_of(country="DE"))
    odd = client.get(reverse("pictures"), {"show": "<script>", "country": "ZZ"})
    assert odd.status_code == 200 and "<script>ZZ" not in odd.content.decode()


@pytest.mark.django_db
@pytest.mark.usefixtures("_assets", "_countries")
def test_each_picture_page_names_the_source_the_author_and_the_licence(client: Client) -> None:
    for item in (ALL[0], pictures_of(kind="landmark")[0]):
        page = client.get(item.url).content.decode()
        assert f'href="{item.source_url}"' in page
        assert f'href="{item.file_page}"' in page
        assert item.licence in page
        assert item.quote not in page
        assert "BreadcrumbList" in page
    assert client.get("/pictures/no-such-picture/").status_code == 404


@pytest.mark.django_db
@pytest.mark.usefixtures("_assets", "_countries")
def test_guides_explore_and_search_engines_lead_to_the_pictures(client: Client) -> None:
    guide = client.get("/country/SE/").content.decode()
    assert '/pictures/stockholm-credit-note/"' in guide and '/pictures/?country=SE"' in guide
    assert 'id="pictures-entry"' in client.get(reverse("explore")).content.decode()
    listed = client.get("/sitemap.xml").content.decode()
    assert "/pictures/stockholm-credit-note/" in listed


@pytest.mark.parametrize(
    ("licence", "page"),
    [
        ("CC0", "publicdomain/zero/1.0/"),
        ("Public domain", "publicdomain/mark/1.0/"),
        ("CC BY-SA 4.0", "licenses/by-sa/4.0/"),
        ("CC BY-SA 3.0 de", "licenses/by-sa/3.0/de/"),
    ],
)
def test_a_licence_has_its_own_page(licence, page):
    picture = replace(all_pictures()[0], licence=licence)
    assert picture.licence_url == f"https://creativecommons.org/{page}"


@pytest.mark.django_db
def test_image_search_learns_who_made_a_picture(client):
    picture = all_pictures()[0]
    body = client.get(picture.url).content.decode()
    found = re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.DOTALL)
    (details,) = [data for text in found if (data := json.loads(text))["@type"] == "ImageObject"]

    assert details["creditText"] == picture.creator
    assert details["license"] == picture.licence_url
    assert details["acquireLicensePage"] == picture.file_page
    assert details["contentUrl"].startswith("http://testserver/")
