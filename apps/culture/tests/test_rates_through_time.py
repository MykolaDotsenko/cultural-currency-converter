from __future__ import annotations

import re
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.culture.money_history import MONEY_COUNTRIES, load_money_history
from apps.culture.rate_history import (
    RATE_COUNTRIES,
    crossing_years,
    in_todays_money,
    price_ratio,
    price_years,
    rate_years,
    year_rate,
)
from apps.culture.rates_through_time import (
    VIEW_BOTH,
    VIEW_PLACES,
    VIEW_TIMES,
    RateQuestion,
    tell_rate_story,
)
from apps.culture.rates_through_time_chart import build_rate_line
from apps.culture.rates_through_time_presentation import (
    JOURNEYS,
    _percent,
    build_rates_component,
)
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401


def _story(view, home, there, year, later=0, amount="100", money=""):
    return tell_rate_story(RateQuestion(view, home, there, year, later, Decimal(amount), money))


def _component(*args, **kwargs):
    return build_rates_component(_story(*args, **kwargs))


def test_every_country_of_the_application_has_unbroken_rates():
    assert len(RATE_COUNTRIES) == 31
    for code in RATE_COUNTRIES:
        years = rate_years(code, "US")
        assert years.last >= 2025
        assert all(year_rate("US", code, year) > 0 for year in years.all())


def test_two_independent_sources_agree():
    """The Federal Reserve rates of the time machine, against the World Bank rates used here."""

    # India and Thailand report another kind of rate in years with two of them.
    known = {("IN", 1973), ("IN", 1992), ("IN", 1993), ("TH", 2007), ("TH", 2008)}
    known |= {("PT", 1984), ("PT", 1985)}
    history, compared, apart = load_money_history(), 0, set()
    for code in MONEY_COUNTRIES:
        for year in range(1971, 2025):
            other = history.usd_rate(code, year)
            if other is None or code == "US" or year not in rate_years(code, "US"):
                continue
            compared += 1
            theirs = in_todays_money(Decimal(other), MONEY_COUNTRIES[code].era(year))
            if abs(year_rate("US", code, year) / theirs - 1) > Decimal("0.01"):
                apart.add((code, year))
    assert compared > 900
    assert apart <= known


def test_famous_rates_read_as_people_remember_them():
    # 360 yen to the dollar until 1971, 2.80 dollars to the pound until 1967.
    assert _component(VIEW_PLACES, "US", "JP", 1970)["result"].replace("\xa0", "") == "¥36000"
    assert _component(VIEW_PLACES, "GB", "US", 1965, amount="1")["result"] == "US$2.80"


def test_the_sum_is_in_the_money_of_its_year_unless_named():
    story = _story(VIEW_PLACES, "DE", "FR", 1985)
    assert story.money.code == "DEM"
    in_euros = _story(VIEW_PLACES, "DE", "FR", 1985, money="EUR")
    assert in_euros.result / story.result == pytest.approx(Decimal("1.95583"))
    assert any("marks" in note for note in build_rates_component(in_euros)["notes"])


def test_marks_after_the_changeover_keep_their_fixed_worth():
    component = _component(VIEW_PLACES, "DE", "FI", 2010, money="DEM")
    assert component["result"] == "€51.13"
    assert any("€51.13" in note for note in component["notes"])


def test_two_years_in_one_country():
    component = _component(VIEW_TIMES, "US", "UA", 1997, 2025)
    assert [plate["figure"] for plate in component["plates"]] == ["₴186", "₴4169"]
    assert component["lines"][0] == "In 2025 US$100 cost 22 times as much as in 1997."
    assert "13% less in Ukraine" in component["lines"][1]


def test_without_a_price_record_nothing_is_said_about_shops():
    component = _component(VIEW_TIMES, "US", "BR", 1995, 2020)
    assert len(component["lines"]) == 1
    assert component["time_machine_url"] == ""


def test_crossing_the_border_and_the_years_multiplies_both_steps():
    story = _story(VIEW_BOTH, "IT", "US", 1970, 2020, "10000")
    crossed = Decimal(10000) / Decimal("1936.27") * year_rate("IT", "US", 1970)
    assert story.crossed == pytest.approx(crossed)
    assert story.result == pytest.approx(crossed * price_ratio("US", 1970, 2020))
    assert story.line[1970] == pytest.approx(crossed)


def test_years_outside_the_record_move_to_the_nearest_with_a_word():
    component = _component(VIEW_PLACES, "PL", "UA", 1970)
    assert component["year"] == 1997
    assert "There is no figure for 1970" in component["notes"][0]
    assert _story(VIEW_TIMES, "US", "JP", 1980).later == 2025


def test_a_fixed_rate_is_named_and_a_moving_one_is_not():
    fixed = "From 1960 to 1970 this rate was fixed and did not move."
    assert fixed in _component(VIEW_PLACES, "US", "JP", 1965)["notes"]
    assert not _component(VIEW_PLACES, "US", "JP", 1985)["notes"]


@pytest.mark.parametrize("there", sorted(RATE_COUNTRIES))
@pytest.mark.parametrize("home", ["US", "DE", "TR", "UA"])
def test_every_pair_answers_in_every_view(home, there):
    if home == there:
        return
    for view in (VIEW_PLACES, VIEW_TIMES, VIEW_BOTH):
        if view == VIEW_BOTH and price_years(there) is None:
            continue
        story = _story(view, home, there, 1990, 2015)
        component = build_rates_component(story)
        assert component["result"]
        for chart in component["charts"]:
            points = [
                tuple(map(float, point.split(","))) for point in str(chart["line"]).split(" ")
            ]
            assert len(points) == len(story.line)
            assert all(
                chart["left"] <= x <= chart["right"] and chart["top"] <= y <= chart["baseline"]
                for x, y in points
            )
            assert all(tick["y"] <= chart["baseline"] for tick in chart["ticks"])
            assert chart["ticks"]
            # The script finds a year by its place in the line, so the years have no gaps.
            assert sorted(story.line) == list(range(min(story.line), max(story.line) + 1))


def test_the_chart_marks_stand_on_the_line():
    story = _story(VIEW_TIMES, "US", "TR", 1980, 2025, "1")
    chart = build_rate_line(story, label=str)[0]
    points = str(chart["line"]).split(" ")
    index = 1980 - min(story.line)
    assert f"{chart['marks'][0]['x']},{chart['marks'][0]['y']}" == points[index]
    assert chart["log"] is True


def test_a_country_without_prices_cannot_be_the_place_of_both():
    assert crossing_years("US", "AE") is None
    with pytest.raises(ValueError, match="no price record"):
        _story(VIEW_BOTH, "US", "AE", 1990)
    tabs = _component(VIEW_PLACES, "US", "AE", 1990)["tabs"]
    assert "to=GB" in tabs[2]["url"]


def test_ready_stories_can_be_told():
    for question, _title in JOURNEYS:
        assert tell_rate_story(question).result > 0


@pytest.mark.django_db
def test_the_page_opens_with_an_answer_and_asks_no_provider(client, _assets, monkeypatch):  # noqa: F811
    monkeypatch.setattr("urllib.request.urlopen", None)
    page = client.get("/rates/")
    text = page.content.decode()
    assert page.status_code == 200
    assert "Rates through time" in text.split("<footer")[0]
    assert text.count('type="range"') == 1
    assert client.get("/rates/?view=times&from=US&to=UA").content.decode().count("range") >= 2


@pytest.mark.django_db
def test_every_link_of_the_page_leads_to_an_answer(client, _assets):  # noqa: F811
    text = client.get("/rates/?view=both&from=DE&to=JP&year=1975&amount=100").content.decode()
    links = {link.replace("&amp;", "&") for link in re.findall(r'href="(/rates/[^"]+)"', text)}
    assert len(links) > 10
    for link in links:
        assert client.get(link).status_code == 200, link


@pytest.mark.django_db
def test_mistakes_keep_the_years_and_show_the_way_on(client, _assets):  # noqa: F811
    query = "/rates/?view=times&from=US&to=UA&year=2001&later=2010&amount=abc"
    assert client.get(query).status_code == 400
    page = client.get(query, headers={"HX-Request": "true"})
    assert page.status_code == 422
    assert '<input type="hidden" name="year" value="2001">' in page.content.decode()
    same = client.get("/rates/?from=UA&to=UA&year=2001&amount=5")
    assert "view=times&amp;from=US&amp;to=UA" in same.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("year", ["", "abc", "0", "99999999", "-5", "²"])
def test_an_odd_year_is_never_an_error(client, _assets, year):  # noqa: F811
    page = client.get("/rates/", {"from": "US", "to": "JP", "amount": "100", "year": year})
    assert page.status_code == 200


@pytest.mark.django_db
def test_the_picture_can_be_saved(client):
    picture = client.get("/rates/picture.jpg?view=times&from=US&to=UA&year=1997&amount=100")
    assert picture["Content-Type"] == "image/jpeg"
    assert client.get("/rates/picture.jpg?from=US&to=US&amount=1").status_code == 404


@pytest.mark.django_db
def test_a_rate_in_one_year_also_says_what_the_sum_bought(client):
    page = client.get(
        reverse("rates_through_time"),
        {"view": "places", "from": "US", "to": "JP", "year": "1970", "amount": "100"},
    ).content.decode()

    assert "In 1970 ¥36" in page
    assert "bought about as much in Japan as ¥" in page
    assert "data-rates-play" in page
    # The streets of both countries come along, so they change with the slider.
    assert '"photos": {"JP"' in page
    assert 'data-rates-country="US"' in page


@pytest.mark.parametrize(
    ("ratio", "text"),
    [("0.42", "58%"), ("1.32", "32%"), ("0.004", "99.6%"), ("0.00000001", "99.9%")],
)
def test_a_loss_is_never_called_complete_while_something_is_left(ratio, text):
    assert _percent(Decimal(ratio)) == text
