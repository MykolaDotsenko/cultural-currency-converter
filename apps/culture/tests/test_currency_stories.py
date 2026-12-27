from __future__ import annotations

import json
from datetime import date
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command
from django.db import DatabaseError, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.countries.currency_list import new_currencies
from apps.countries.models import Currency
from apps.culture import currency_story_seed
from apps.culture.currency_stories import (
    SPOKEN_NAMES,
    StoryPart,
    currency_stories,
    places_using,
    story_gaps,
)
from apps.culture.currency_story_seed import load_currency_stories, seed_currency_stories
from apps.culture.models import StoryMoment, StoryMomentStatus
from apps.culture.provenance import is_valid_provenance_url

# What we could not confirm at an open source on 23 December 2026. The pages leave these out.
KNOWN_GAPS = {
    "AED": (StoryPart.BEGINNING,),
    "CNY": (StoryPart.SURPRISE,),
    "MXN": (StoryPart.SURPRISE,),
    "NZD": (StoryPart.SURPRISE, StoryPart.BEGINNING),
    "SGD": (StoryPart.SURPRISE, StoryPart.BEGINNING),
    "THB": (StoryPart.BEGINNING,),
}
# Old money that old conversions need. It has no stories yet, so no list of stories names it.
WITHOUT_STORIES = {"DEM", "ESP", "ITL", "NLG", "PTE"}


@pytest.fixture
def stories(db, settings):
    settings.VITE_DEV_SERVER_ENABLED = True
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_story_data", stdout=StringIO())


def test_every_story_keeps_the_sentence_of_its_source():
    for spec in load_currency_stories():
        label = f"{spec['code']} {spec['part']}"
        assert spec["quote"].strip(), label
        assert spec["source_name"] and is_valid_provenance_url(spec["source_url"]), label
        assert bool(spec["source2_url"]) == bool(spec["quote2"]) == bool(spec["source2_name"])
        assert date.fromisoformat(spec["checked"]), label


def test_every_story_can_be_read_in_half_a_minute():
    for spec in load_currency_stories():
        assert len(spec["title"]) <= 60, spec["title"]
        assert len(spec["text"].split()) <= 45, spec["title"]


@pytest.mark.django_db
def test_gaps_are_exactly_the_ones_we_know(stories):
    # Money without a guide has a rate and no story, and no page promises one.
    codes = set(Currency.objects.values_list("code", flat=True)) - {
        currency.code for currency in new_currencies()
    }

    assert codes == set(SPOKEN_NAMES) | WITHOUT_STORIES
    assert story_gaps(codes) == KNOWN_GAPS | dict.fromkeys(WITHOUT_STORIES, tuple(StoryPart))


@pytest.mark.django_db
def test_the_gap_report_names_missing_parts_and_can_fail(stories):
    text = StringIO()
    call_command("report_currency_stories", stdout=text)
    assert "THB: missing beginning" in text.getvalue()

    data = StringIO()
    call_command("report_currency_stories", "--json", stdout=data)
    assert json.loads(data.getvalue())

    with pytest.raises(CommandError):
        call_command("report_currency_stories", "--strict", stdout=StringIO())


@pytest.mark.django_db
def test_stories_come_in_order_and_in_two_queries(stories):
    with CaptureQueriesContext(
        connection,
    ) as captured:
        found = currency_stories(("CAD", "EUR", "XXX"))

    assert len(captured) == 2
    assert [story.part for story in found["CAD"].stories] == list(StoryPart)
    assert found["CAD"].lead.title == "Lost tools put the loon on the dollar coin"
    assert [source.name for source in found["CAD"].lead.sources] == [
        "Royal Canadian Mint",
        "CBC News",
    ]
    # Only the beginning has a year to print large.
    assert [story.year for story in found["CAD"].stories] == ["", "", "1858"]
    assert found["XXX"].lead is None


@pytest.mark.django_db
def test_a_new_version_replaces_the_one_before(stories):
    changed = tuple(
        {**spec, "version": 2, "title": "A better title"}
        if (spec["code"], spec["part"]) == ("CAD", "surprise")
        else spec
        for spec in load_currency_stories()
    )
    with patch.object(currency_story_seed, "load_currency_stories", return_value=changed):
        created, _ = seed_currency_stories()

    assert created == 1
    assert currency_stories(("CAD",))["CAD"].lead.title == "A better title"
    old = StoryMoment.objects.get(external_id="currency:CAD:surprise:1")
    assert old.status == StoryMomentStatus.RETIRED


@pytest.mark.django_db
def test_page_tells_the_story_with_sources_and_ways_on(client, stories):
    response = client.get(reverse("currency_story", args=["CAD"]))
    body = " ".join(response.content.decode().split())

    assert response.status_code == 200
    assert "<h1> The story of the Canadian dollar </h1>" in body
    assert "Used in Canada" in body
    assert body.count("data-story-part=") == 3
    assert "https://www.mint.ca/en/blog/2022-07-a-tale-of-two-designs-loonie" in body
    assert 'href="/country/CA/"' in body
    assert "/time-machine/" in body.split("<footer")[0]
    assert 'data-country-theme="ca"' in body


@pytest.mark.django_db
def test_page_of_shared_money_shows_the_country_the_reader_came_from(client, stories):
    url = reverse("currency_story", args=["eur"])

    assert client.get(url, {"place": "PT"}).context["place"].iso2 == "PT"
    # A country that does not use the euro is ignored.
    assert client.get(url, {"place": "JP"}).context["place"].iso2 != "JP"


@pytest.mark.django_db
def test_old_money_is_not_offered_for_conversion(client, stories):
    response = client.get(reverse("currency_story", args=["FIM"]))
    body = " ".join(response.content.decode().split())

    assert "Once used in Finland" in body
    assert "Convert to FIM" not in body
    markka = Currency.objects.get(code="FIM")
    assert [place.iso2 for place in places_using(markka, date(2026, 12, 23))] == ["FI"]


@pytest.mark.django_db
def test_page_leaves_out_what_was_not_confirmed(client, stories):
    body = client.get(reverse("currency_story", args=["SGD"])).content.decode()

    assert body.count("data-story-part=") == 1
    assert 'data-story-part="origin"' in body


@pytest.mark.django_db
def test_unknown_currency_is_404_and_a_broken_database_is_503(client, stories):
    assert client.get("/currency/XXX/").status_code == 404
    with patch(
        "apps.culture.currency_story_views.currency_stories", side_effect=DatabaseError("down")
    ):
        response = client.get(reverse("currency_story", args=["CAD"]))
    assert response.status_code == 503
    assert b"Converting money still works" in response.content


@pytest.mark.django_db
def test_country_guide_tells_one_story_and_leads_to_the_rest(client, stories):
    call_command("seed_destination_context", stdout=StringIO())
    body = client.get(reverse("country_money_profile", args=["CA"])).content.decode()

    assert "Lost tools put the loon on the dollar coin" in body
    assert "/currency/CAD/?place=CA" in body
    assert "Dollars and cents from New Year" not in body


@pytest.mark.django_db
def test_events_of_other_countries_stay_off_the_page_of_a_pair(client, stories):
    response = client.get(
        reverse("money_culture_story"),
        {
            "source_country": "FI",
            "source_currency": "EUR",
            "destination_country": "CA",
            "destination_currency": "CAD",
            "selected_date": "2026-12-23",
            "historical": "0",
        },
    )
    body = response.content.decode()

    assert "Finland adopted the euro" in body
    assert "France adopted the euro" not in body
    assert "Lost tools put the loon on the dollar coin" in body
