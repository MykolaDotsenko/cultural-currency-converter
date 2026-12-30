from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.core.cache import cache
from django.utils import timezone
from PIL import Image

from apps.common.public_pages import OPEN_PAGES
from apps.exchange.cache import LatestQuoteGateway, latest_cache_key, serialize_quote
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, RateQuote
from apps.exchange.pair_page import round_sum, sum_ladder, year_average
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    priced_places,
)


class SilentProvider:
    """A public page that asks this provider for anything fails its test."""

    def __getattr__(self, name: str):
        raise AssertionError(f"A page view asked the rate provider for {name}")


@pytest.fixture
def public(client, monkeypatch, priced_places):  # noqa: F811
    cache.clear()
    monkeypatch.setattr(
        "apps.exchange.views.build_latest_quote_gateway",
        lambda: LatestQuoteGateway(SilentProvider()),
    )
    yield client
    cache.clear()


def _keep_rate(base="EUR", quote="JPY", rate="174.5", *, age=timedelta(hours=1)):
    fetched = timezone.now() - age
    cache.set(
        latest_cache_key(base, quote, DEFAULT_SOURCE_POLICY),
        serialize_quote(
            RateQuote(
                base_currency=base,
                quote_currency=quote,
                rate=Decimal(rate),
                requested_date=None,
                effective_date=fetched.date(),
                fetched_at=fetched,
                provider_policy=DEFAULT_SOURCE_POLICY,
                provider_keys=("ecb",),
                historical=False,
            )
        ),
    )


def _text(response) -> str:
    return " ".join(response.content.decode().split())


def test_the_last_kept_rate_answers_with_its_date(public):
    _keep_rate()
    response = public.get("/convert/eur/jpy/")

    pair = response.context["pair"]
    assert pair["rate"]["result"] == "17\u00a0450 JPY"
    assert pair["rate"]["of_the_day"]
    assert "noindex" not in _text(response)
    counts = {row["label"]: row["equivalent"] for row in pair["price_groups"][0]["prices"]}
    # 17 450 yen at 800 to 2000 a meal.
    assert counts["casual_meal"] == "About 8\u201321"
    assert [row["result"] for row in pair["rate"]["ladders"][1]["rows"]][:2] == [
        "2.87 EUR",
        "5.73 EUR",
    ]


@pytest.mark.parametrize("age", [timedelta(days=2), timedelta(days=9)])
def test_an_old_rate_is_never_renewed_by_a_visit(public, age):
    _keep_rate(age=age)
    pair = public.get("/convert/eur/jpy/").context["pair"]

    # Within a week it is still the last rate; after that the yearly average is more honest.
    assert pair["rate"]["of_the_day"] is (age < timedelta(days=7))


def test_without_a_kept_rate_the_yearly_average_is_named(public):
    response = public.get("/convert/eur/jpy/")
    rate = response.context["pair"]["rate"]

    assert not rate["of_the_day"]
    assert rate["when"].startswith("the average rate of 20")
    assert "Convert below to see the rate of today." in _text(response)


def test_a_small_unit_keeps_its_figures(public):
    line = public.get("/convert/jpy/eur/").context["pair"]["rate"]["line"]

    assert re.fullmatch(r"1 JPY was 0\.00\d{3,4} EUR", line)


def test_a_pair_without_any_rate_shows_prices_and_stays_out_of_search(public):
    # No open yearly series covers the zloty yet.
    response = public.get("/convert/eur/pln/")

    assert response.context["pair"]["rate"] is None
    assert '<meta name="robots" content="noindex">' in _text(response)
    assert "What things cost in Warsaw" in _text(response)
    assert "/convert/eur/pln/" not in public.get("/sitemap.xml").content.decode()


def test_the_second_currency_takes_its_ukrainian_case(public):
    text = _text(public.get("/uk/convert/eur/jpy/"))

    assert "Євро до єни" in text
    assert "Євро до єна" not in text
    assert "Yen" not in text


@pytest.mark.parametrize("path", ["/convert/eur/eur/", "/convert/eur/xxx/", "/convert/usd/jpy/"])
def test_there_is_no_page_without_checked_prices(public, path):
    assert public.get(path).status_code == 404
    assert public.get(f"{path}picture.jpg").status_code == 404


def test_one_address_for_one_pair(public):
    response = public.get("/convert/EUR/jpy/")

    assert response.status_code == 301
    assert response["Location"] == "/convert/eur/jpy/"
    assert (
        '<link rel="canonical" href="http://testserver/convert/eur/jpy/">'
        in public.get("/convert/eur/jpy/?utm_source=x").content.decode()
    )


def test_an_average_older_than_two_years_does_not_count():
    assert year_average("EUR", "JPY", today=date(2026, 6, 1)) is not None
    assert year_average("EUR", "JPY", today=date(2040, 6, 1)) is None


def test_sums_suit_the_size_of_the_money():
    assert round_sum("EUR") == 100
    assert round_sum("JPY") == 10_000
    assert sum_ladder("EUR") == (5, 10, 20, 50, 100, 200, 500, 1000)


@pytest.mark.parametrize(
    "path",
    [
        "/convert/eur/jpy/picture.jpg",
        "/convert/eur/pln/picture.jpg",
        "/country/JP/picture.jpg",
        "/city/JP/tokyo/picture.jpg",
        "/currency/JPY/picture.jpg",
        "/country/JP/landmark.jpg",
        "/country/FI/landmark.jpg?year=1968",
        "/country/FI/landmark.jpg?year=999999",
    ],
)
def test_every_link_picture_is_a_light_jpeg(public, path):
    response = public.get(path)
    image = Image.open(BytesIO(response.content))

    assert (image.format, image.size) == ("JPEG", (1200, 630))
    assert len(response.content) < 300_000


@pytest.mark.parametrize(
    "path",
    ["/convert/eur/jpy/", "/country/JP/", "/city/JP/tokyo/", "/currency/JPY/", "/time-machine/"],
)
def test_a_link_preview_is_never_webp(public, path):
    text = public.get(path).content.decode()
    picture = re.search(r'property="og:image"\s+content="http://testserver([^"]+)"', text)

    assert picture is not None
    assert public.get(picture[1].replace("&amp;", "&"))["Content-Type"] == "image/jpeg"


@pytest.mark.parametrize(
    "path",
    ["/country/ZZ/picture.jpg", "/city/JP/nowhere/picture.jpg", "/currency/XXX/picture.jpg",
     "/country/ZZ/landmark.jpg"],
)  # fmt: skip
def test_nothing_is_drawn_for_an_unknown_place(public, path):
    assert public.get(path).status_code == 404


def test_every_listed_page_opens_and_names_the_same_address(public, monkeypatch):
    from apps.exchange.tests.test_usual_day import Gateway

    # Open pages may show an example at the rate of the day; a named page never asks for one.
    paths = re.findall(
        r"<loc>https?://testserver([^<]+)</loc>", public.get("/sitemap.xml").content.decode()
    )
    # Every address has a twin in Ukrainian. One language is enough here.
    twins = [path for path in paths if path.startswith("/uk/")]
    paths = [path for path in paths if not path.startswith("/uk/")]
    assert sorted(twins) == sorted("/uk" + path for path in paths)
    assert {"/convert/eur/jpy/", "/country/JP/", "/city/JP/tokyo/", "/explore/"} <= set(paths)
    named = [
        path
        for path in paths
        if re.match(r"/(convert|country|city|currency|pictures|prices)/.|/time-machine/[A-Z]", path)
    ]
    assert len(paths) - len(named) == len(OPEN_PAGES)

    def check(path):
        response = public.get(path)
        text = response.content.decode()
        assert response.status_code == 200, path
        assert f'<link rel="canonical" href="http://testserver{path}">' in text, path
        assert not re.search(r'name="robots"\s+content="noindex', text), path

    for path in named:
        check(path)
    monkeypatch.setattr("apps.exchange.views.build_latest_quote_gateway", lambda: Gateway())
    for path in set(paths) - set(named):
        check(path)


def test_a_shared_answer_does_not_point_at_the_bare_page(public):
    text = public.get("/time-machine/?country=FI&year=1972&amount=100").content.decode()

    assert "canonical" not in text


def test_crawlers_stay_off_addresses_that_can_ask_for_a_rate(public):
    text = public.get("/robots.txt").content.decode()
    previews, everyone = text.split("User-agent: *\n")

    assert "Disallow: /*?" in everyone
    assert "Sitemap: http://testserver/sitemap.xml" in everyone
    # A messenger has to read the shared address to draw its preview.
    assert "/*?" not in previews
    assert "Disallow: /accounts/" in previews
