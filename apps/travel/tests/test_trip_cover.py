from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.countries.backdrops import COUNTRY_BACKDROPS
from apps.countries.models import City, Country, Currency
from apps.countries.place_photos import chosen_photo, place_photos
from apps.travel.models import (
    SavedScenario,
    SavedScenarioKind,
    SavedScenarioObservation,
    SavedScenarioObservationKind,
)
from apps.travel.trip_cover import build_trip_cover, travel_dates_text


@pytest.fixture(autouse=True)
def vite_test_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def trip(db):
    owner = get_user_model().objects.create_user("cover-owner", password="Owner-Password-865!")
    japan = Country.objects.create(iso2="JP", iso3="JPN", name="Japan")
    scenario = SavedScenario.objects.create(
        user=owner,
        kind=SavedScenarioKind.TRIP,
        title="Cherry blossoms with Mum",
        source_currency=Currency.objects.create(code="EUR", name="Euro"),
        destination_currency=Currency.objects.create(
            code="JPY", name="Japanese yen", minor_units=0
        ),
        destination_country=japan,
        destination_city=City.objects.create(country=japan, slug="tokyo", name="Tokyo"),
        source_amount=Decimal("1400"),
        travel_start_date=date(2027, 3, 28),
        travel_end_date=date(2027, 4, 6),
    )
    SavedScenarioObservation.objects.create(
        scenario=scenario,
        kind=SavedScenarioObservationKind.INITIAL,
        input_amount=Decimal("1400"),
        output_amount=Decimal("254800"),
        rate=Decimal("182"),
        effective_date=date(2026, 12, 18),
        fetched_at=timezone.now(),
        provider_keys=["synthetic-test"],
    )
    return scenario


def _save(client, trip, **changes):
    url = reverse("trip_cover", args=(trip.pk,))
    version = client.get(url).context["version"]
    data = {"version": version, "title": trip.title, "cover_photo": "mount-fuji-chureito"}
    headers = changes.pop("headers", {})
    return client.post(url, data | changes, headers=headers)


@pytest.mark.parametrize("country_code", sorted(COUNTRY_BACKDROPS))
def test_every_country_offers_distinct_photographs_that_exist(country_code):
    photos = place_photos(country_code)

    assert len(photos) >= 5
    assert len({photo.key for photo in photos}) == len(photos)
    assert all(photo.file.is_file() for photo in photos)


def test_a_city_leads_with_its_own_photograph():
    first = place_photos("JP", "tokyo")[0]

    assert first.city_slug == "tokyo"
    assert place_photos("JP")[0].key == "mount-fuji-chureito"
    assert chosen_photo("JP", "tokyo", "gone-from-the-catalogue") == first
    assert chosen_photo("XX") is None


@pytest.mark.parametrize(
    ("start", "end", "text"),
    [
        (None, None, ""),
        (date(2027, 3, 12), None, "12 March 2027"),
        (date(2027, 3, 12), date(2027, 3, 18), "12\u201318 March 2027"),
        (date(2027, 3, 28), date(2027, 4, 6), "28 March \u2013 6 April 2027"),
        (date(2026, 12, 28), date(2027, 1, 3), "28 December 2026 \u2013 3 January 2027"),
    ],
)
def test_dates_read_like_a_person_wrote_them(start, end, text):
    assert travel_dates_text(start, end) == text


def test_the_budget_stays_off_the_cover_until_it_is_asked_for(trip):
    photo = chosen_photo("JP", "tokyo")
    assert photo is not None
    hidden = build_trip_cover(trip, photo)
    trip.cover_shows_amount = True
    shown = build_trip_cover(trip, photo)

    assert hidden.figure == hidden.figure_note == ""
    assert shown.figure == "1400 EUR"
    assert shown.figure_note == "254\u00a0800 JPY at the rate of 18 December 2026"
    assert shown.kicker == "Tokyo, Japan"
    assert shown.lines == ("28 March \u2013 6 April 2027",)


@pytest.mark.parametrize(("title", "whole"), [("Дві тижні в Токіо", True), ("東京 2027", False)])
def test_a_name_the_fonts_cannot_draw_gives_way_to_the_place(client, trip, title, whole):
    trip.title = title
    trip.save()
    client.force_login(trip.user)

    page = client.get(reverse("trip_cover", args=(trip.pk,)))

    assert page.context["cover_title"] == (title if whole else "Tokyo")
    assert ("cannot draw all of these letters" in page.content.decode()) is not whole


def test_the_choice_is_saved_and_shown_on_the_trip_itself(client, trip):
    client.force_login(trip.user)

    response = _save(client, trip, title="Spring in Tokyo", cover_shows_amount="on")

    assert response.status_code == 302
    trip.refresh_from_db()
    assert trip.cover_photo == "mount-fuji-chureito"
    assert trip.title == "Spring in Tokyo"
    assert trip.cover_shows_amount
    detail = client.get(reverse("saved_scenario_detail", args=(trip.pk,)))
    assert detail.context["trip_cover"]["landmark"].startswith("Mount Fuji")
    assert reverse("trip_cover", args=(trip.pk,)) in detail.content.decode()


def test_a_change_in_the_page_answers_with_a_new_picture(client, trip):
    client.force_login(trip.user)
    before = client.get(reverse("trip_cover", args=(trip.pk,))).context["picture_url"]

    response = _save(client, trip, headers={"HX-Request": "true"})

    assert response.status_code == 200
    assert "Saved. The cover is up to date." in response.content.decode()
    assert response.context["picture_url"] != before


def test_an_old_tab_never_overwrites_a_newer_name(client, trip):
    client.force_login(trip.user)
    url = reverse("trip_cover", args=(trip.pk,))
    version = client.get(url).context["version"]
    _save(client, trip, title="Newer name")
    stale = {"version": version, "title": "Old name", "cover_photo": "mount-fuji-chureito"}

    plain = client.post(url, stale)
    enhanced = client.post(url, stale, headers={"HX-Request": "true"})

    assert (plain.status_code, enhanced.status_code) == (409, 200)
    assert "changed in another tab" in enhanced.content.decode()
    trip.refresh_from_db()
    assert trip.title == "Newer name"


def test_a_photograph_from_elsewhere_is_refused(client, trip):
    client.force_login(trip.user)

    assert _save(client, trip, cover_photo="burj-al-arab").status_code == 422
    trip.refresh_from_db()
    assert trip.cover_photo == ""


def test_the_picture_is_one_private_a4_sheet(client, trip):
    client.force_login(trip.user)

    response = client.get(reverse("trip_cover_picture", args=(trip.pk,)))

    assert response["Content-Type"] == "image/jpeg"
    assert "no-store" in response["Cache-Control"]
    assert "Cherry" not in response["Content-Disposition"]
    with Image.open(BytesIO(response.content)) as picture:
        assert abs(picture.height / picture.width - 297 / 210) < 0.002
    assert len(response.content) < 900_000


@pytest.mark.parametrize("name", ["trip_cover", "trip_cover_picture"])
def test_only_the_owner_of_a_trip_with_a_place_has_a_cover(client, trip, name):
    url = reverse(name, args=(trip.pk,))
    assert client.get(url).status_code == 302

    client.force_login(get_user_model().objects.create_user("stranger", password="Pw-865-long!"))
    assert client.get(url).status_code == 404

    client.force_login(trip.user)
    SavedScenario.objects.filter(pk=trip.pk).update(kind=SavedScenarioKind.SHOPPING)
    assert client.get(url).status_code == 404
