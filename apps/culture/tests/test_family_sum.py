from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from PIL import Image

from apps.culture.family_sum import (
    MAX_STORY,
    MAX_WHOSE,
    FamilySum,
    FamilySumTokenError,
    FamilyWords,
    build_family_token,
    clean_words,
    load_family_token,
)
from apps.culture.family_sum_presentation import build_family_sum_component
from apps.culture.models import FamilySumReport
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.time_machine import DIRECTION_THEN, build_trip, sample_amount, year_range

_SUM = {"country": "IT", "year": "1965", "amount": "80000"}
_WORDS = {"whose": "Grandmother\u2019s first pay", "story": "A month at the mill in Turin"}

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def _text(response) -> str:
    return " ".join(response.content.decode().split())


@pytest.fixture
def shared(client):
    response = client.post(reverse("share_family_sum"), _SUM | _WORDS)
    assert response.status_code == 200
    return response


def _token(response) -> str:
    return parse_qs(urlsplit(response.context["share_url"]).query)["t"][0]


def test_the_page_opens_with_an_example_and_answers_the_sum(client):
    text = _text(client.get(reverse("family_sum")))

    assert "An example. Put in your own sum below." in text
    assert "80 000 lire" in text
    assert "\u20ac1030" in text
    assert "not of wages or wealth" in text


def test_every_country_gives_a_keepsake_in_the_money_of_its_first_year():
    for country in MONEY_COUNTRIES.values():
        for year in year_range(country.iso2):
            amount = sample_amount(country, year)
            trip = build_trip(country, year=year, amount=amount, direction=DIRECTION_THEN)
            family = build_family_sum_component(FamilySum(trip, FamilyWords()))
            assert family["then"]
            assert family["now"]
            assert family["money"] == country.era(year).plural


def test_words_never_enter_the_address_of_the_ordinary_page(client):
    text = _text(client.get(reverse("family_sum"), _SUM | _WORDS))

    assert "Grandmother\u2019s first pay</span>" not in text
    assert "They stay in this browser until you choose to share them" in text


def test_the_preview_shows_what_the_link_will_show_and_stores_nothing(client, shared):
    preview = _text(shared)
    page = client.get(shared.context["share_url"])

    for words in _WORDS.values():
        assert words in preview
        assert words in _text(page)
    assert page.context["family"] == shared.context["family"]
    assert not FamilySumReport.objects.exists()


def test_a_shared_page_is_kept_out_of_search_and_caches(client, shared):
    page = client.get(shared.context["share_url"])

    for response in (shared, page):
        assert response["X-Robots-Tag"] == "noindex, nofollow"
        assert "private" in response["Cache-Control"]
        assert "no-store" in response["Cache-Control"]
    picture = client.get(shared.context["picture_url"])
    assert "no-store" in picture["Cache-Control"]
    assert Image.open(BytesIO(picture.content)).size == (1200, 630)


def test_words_are_escaped_and_cut_to_length(client):
    response = client.post(
        reverse("share_family_sum"),
        _SUM | {"whose": "<script>alert(1)</script>", "story": "Fine"},
    )

    assert "<script>alert(1)" not in response.content.decode()
    assert "&lt;script&gt;alert(1)" in response.content.decode()
    too_long = client.post(reverse("share_family_sum"), _SUM | {"whose": "x" * (MAX_WHOSE + 1)})
    assert too_long.status_code == 400


def test_control_and_direction_characters_are_removed():
    assert clean_words("a\u202eb\x00c\n d", MAX_STORY) == "abc d"


@pytest.mark.parametrize("token", ["", "nonsense", "x" * 3000])
def test_a_broken_link_is_not_found(client, token):
    for name in ("shared_family_sum", "family_sum_picture"):
        assert client.get(reverse(name), {"t": token}).status_code == 404
    with pytest.raises(FamilySumTokenError):
        load_family_token(token)


def test_a_changed_link_is_refused(client, shared):
    token = _token(shared)
    # One link in a thousand already ends in the letters a fixed replacement would write.
    changed = token[:-2] + ("B" if token[-2] == "A" else "A") + token[-1]

    assert client.get(reverse("shared_family_sum"), {"t": changed}).status_code == 404


def test_the_longest_words_still_make_a_link_that_opens():
    country = MONEY_COUNTRIES["JP"]
    trip = build_trip(country, year=1970, amount=Decimal(1000), direction=DIRECTION_THEN)
    words = FamilyWords(
        "".join(chr(0x4E00 + index * 7) for index in range(MAX_WHOSE)),
        "".join(chr(0x5E00 + index * 11) for index in range(MAX_STORY)),
    )

    assert load_family_token(build_family_token(FamilySum(trip, words))).words == words


def test_letters_the_picture_lacks_stay_on_the_page_and_are_announced(client):
    response = client.post(reverse("share_family_sum"), _SUM | {"whose": "\u7956\u6bcd"})

    assert "\u7956\u6bcd" in response.content.decode()
    assert "The picture leaves your words out" in _text(response)
    assert client.get(response.context["picture_url"]).status_code == 200


def test_a_report_hides_the_words_until_a_moderator_restores_them(client, shared):
    token = _token(shared)
    link = shared.context["share_url"]

    reported = client.post(reverse("report_family_sum"), {"t": token})
    assert "The words are hidden while we look at them" in _text(reported)
    hidden = _text(client.get(link))
    assert _WORDS["whose"] not in hidden
    assert "80 000 lire" in hidden

    report = FamilySumReport.objects.get()
    report.words_hidden = False
    report.save()
    assert _WORDS["whose"] in _text(client.get(link))
    # Words that were looked at stay up when someone reports them again.
    again = client.post(reverse("report_family_sum"), {"t": token})
    report.refresh_from_db()
    assert report.reports == 2
    assert "left them up" in _text(again)


def test_a_moderator_can_read_what_was_reported(client, shared):
    client.post(reverse("report_family_sum"), {"t": _token(shared)})
    admin = get_user_model().objects.create_superuser("mod", "mod@example.com", "StrongPass-482!")
    client.force_login(admin)
    report = FamilySumReport.objects.get()

    page = client.get(reverse("admin:culture_familysumreport_change", args=(report.pk,)))

    assert _WORDS["story"] in page.content.decode()


def test_only_a_real_link_can_be_reported(client):
    assert client.post(reverse("report_family_sum"), {"t": "made-up"}).status_code == 404
    assert client.get(reverse("report_family_sum")).status_code == 405
    assert not FamilySumReport.objects.exists()


def test_reports_from_one_address_are_limited_and_still_answered(client, shared, monkeypatch):
    cache.clear()
    monkeypatch.setattr("apps.culture.time_story_views._REPORTS_PER_WINDOW", 1)
    first = client.post(reverse("report_family_sum"), {"t": _token(shared)})
    other = client.post(reverse("share_family_sum"), _SUM | {"whose": "Another"})
    second = client.post(reverse("report_family_sum"), {"t": _token(other)})

    assert first.status_code == 200
    assert second.status_code == 429
    assert "try again in ten minutes" in _text(second)
    assert FamilySumReport.objects.count() == 1


def test_a_report_works_when_the_shared_cache_is_down(client, shared, monkeypatch):
    def fail(*args, **kwargs):
        raise ConnectionError("cache down")

    monkeypatch.setattr("apps.culture.time_story_views.cache.add", fail)

    assert client.post(reverse("report_family_sum"), {"t": _token(shared)}).status_code == 200
    assert FamilySumReport.objects.get().words_hidden
