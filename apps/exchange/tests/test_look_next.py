from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
from django.db import DatabaseError
from django.utils import timezone

from apps.countries.city_positions import distance_km
from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.culture import city_seed
from apps.culture.models import TypicalPrice
from apps.culture.services import PurchaseEquivalent, TypicalPriceContext
from apps.exchange.city_prices import current_city_prices, priced_cities, prices_by_city
from apps.exchange.look_next import NEAR_KM, PlaceOption, Reason, suggest_places
from apps.exchange.tests.test_usual_day import _assets, page, priced_places  # noqa: F401


def _place(token: str, currency: str, **prices: tuple[str, str | None]) -> PlaceOption:
    return PlaceOption(
        token,
        currency,
        {
            category: TypicalPriceContext(
                label=category,
                category=category,
                city=token,
                country_name="",
                currency_code=currency,
                currency_minor_units=2,
                amount_low=Decimal(low),
                amount_high=None if high is None else Decimal(high),
                observed_at=date(2026, 12, 1),
                source_class="",
                confidence="medium",
                source_name="Example",
                source_url="https://example.com/",
                equivalent=PurchaseEquivalent(Decimal(0), Decimal(0), "zero"),
            )
            for category, (low, high) in prices.items()
        },
    )


COPENHAGEN = _place("DK:copenhagen", "DKK", casual_meal=("90", "300"), coffee=("30", "60"))
BERLIN = _place("DE:berlin", "EUR", casual_meal=("10", "30"), coffee=("2.5", "5"))
STOCKHOLM = _place("SE:stockholm", "SEK", casual_meal=("1", "2"))


def _suggest(here, *options, home_country="FI", home_currency="EUR", rate="8"):
    return suggest_places(
        here,
        [here, *options],
        home_country=home_country,
        home_currency=home_currency,
        units_per_home=Decimal(rate),
    )


def test_a_lower_price_comes_first_and_the_nearest_other_place_second():
    first, second = _suggest(COPENHAGEN, STOCKHOLM, BERLIN)

    assert (first.place, first.reason) == (BERLIN, Reason.LOWER_PRICE)
    # The meal overlaps too much, so the coffee is the honest reason.
    assert first.price is not None and first.price.category == "coffee"
    assert (first.price.here_amount.low, first.price.here_amount.high) == (
        Decimal("3.75"),
        Decimal("7.5"),
    )
    assert (second.place, second.reason) == (STOCKHOLM, Reason.NEAR)


def test_the_order_of_the_options_changes_nothing():
    assert _suggest(COPENHAGEN, STOCKHOLM, BERLIN) == _suggest(COPENHAGEN, BERLIN, STOCKHOLM)


def test_a_price_in_money_without_a_known_rate_is_never_called_lower():
    (only,) = _suggest(COPENHAGEN, STOCKHOLM)

    assert (only.reason, only.price) == (Reason.NEAR, None)


@pytest.mark.parametrize(
    ("low", "high", "is_lower"),
    [("3", "6", True), ("3.01", "6", False), ("3", "6.01", False), ("3", None, True)],
)
def test_both_ends_of_a_price_must_be_lower_by_a_fifth(low, high, is_lower):
    (only,) = _suggest(COPENHAGEN, _place("DE:berlin", "EUR", coffee=(low, high)))

    assert (only.reason is Reason.LOWER_PRICE) is is_lower


def test_a_cheaper_place_on_the_other_side_of_the_world_is_no_advice():
    sydney = _place("AU:sydney", "AUD", coffee=("4.5", "8"))
    rome = _place("IT:rome", "EUR", coffee=("1.2", "2.5"))

    assert distance_km(sydney.token, rome.token) > NEAR_KM
    assert _suggest(sydney, rome, rate="1.7") == ()


def test_home_and_the_chosen_country_are_never_suggested():
    turku = _place("FI:turku", "EUR")
    helsinki = _place("FI:helsinki", "EUR")

    assert _suggest(COPENHAGEN, helsinki, turku) == ()
    assert _suggest(helsinki, turku, home_country="PL", home_currency="PLN", rate="0.23") == ()


def test_two_places_are_never_from_one_country():
    chosen = _suggest(
        COPENHAGEN,
        _place("FI:turku", "EUR"),
        _place("FI:helsinki", "EUR"),
        home_country="PL",
        home_currency="PLN",
    )

    assert [item.place.token for item in chosen] == ["FI:turku"]


def test_the_same_money_fills_a_free_seat_even_without_a_position():
    chosen = _suggest(
        _place("PT:lisbon", "EUR"),
        _place("ES:madrid", "EUR"),
        _place("XX:somewhere", "EUR"),
        rate="1",
    )

    assert [(item.place.token, item.reason) for item in chosen] == [
        ("ES:madrid", Reason.NEAR),
        ("XX:somewhere", Reason.SAME_MONEY),
    ]


def test_every_city_with_prices_has_a_position():
    waves = [value for name, value in vars(city_seed).items() if name.endswith("_CITIES")]
    tokens = {f"{city.country_code}:{city.slug}" for wave in waves for city in wave}

    assert len(tokens) > 20
    assert {token for token in tokens if distance_km(token, "FR:paris") is None} == set()
    assert distance_km("FR:paris", "GB:london") == pytest.approx(344, abs=5)
    assert distance_km("NZ:auckland", "US:new-york") == pytest.approx(14200, abs=150)


def test_many_cities_read_the_same_prices_as_one(priced_places, django_assert_num_queries):  # noqa: F811
    today = timezone.localdate()
    helsinki = TypicalPrice.objects.filter(city_ref__slug="helsinki", category="coffee").get()
    # An old price and one without a usable source never stand in for a current one.
    for field, value in (
        ("observed_at", today - timedelta(days=4000)),
        ("source_url", "http://example.com/"),
    ):
        copy = TypicalPrice.objects.get(pk=helsinki.pk)
        copy.pk, copy.amount_low = None, Decimal("0.5")
        copy.label = f"a {field}"
        setattr(copy, field, value)
        TypicalPrice.objects.bulk_create([copy])
    cities = priced_cities(as_of=today)

    with django_assert_num_queries(1):
        together = prices_by_city(cities.values(), as_of=today)
    assert together == {
        token: current_city_prices(city, as_of=today) for token, city in cities.items()
    }
    assert together["FI:helsinki"]["coffee"].amount_low == 3


def _convert(page, **query):  # noqa: F811
    return page(
        "converter",
        **{
            "convert": 1,
            "amount": "600",
            "source_country": "PL",
            "source_currency": "PLN",
            "destination_country": "FI",
            "destination_currency": "EUR",
        }
        | query,
    )


def _suggested_links(text: str) -> list[str]:
    block = text.partition("data-look-next ")[2].partition("</section>")[0]
    return [
        unescape(part.partition('"')[0])
        for part in block.split('href="')[1:]
        if part.startswith("/compare/")
    ]


@pytest.fixture
def _with_stockholm(priced_places):  # noqa: F811
    """Tokyo moves next door, so one conversion has a neighbour to suggest."""

    City.objects.filter(slug="tokyo").update(slug="stockholm", name="Stockholm")
    Country.objects.filter(iso2="JP").update(iso2="SE", iso3="SWE", name="Sweden")


def test_the_result_says_why_and_opens_a_filled_comparison(page, _with_stockholm):  # noqa: F811
    response, text = _convert(page)

    assert response.status_code == 200
    assert text.count("data-look-next-reason=") == 1
    assert 'data-look-next-reason="near"' in text
    assert "About 400 km from Helsinki in a straight line." in text
    (link,) = _suggested_links(text)
    assert parse_qs(urlsplit(link).query) == {
        "amount": ["600"],
        "source_currency": ["PLN"],
        "left_destination": ["FI:helsinki"],
        "right_destination": ["SE:stockholm"],
    }


def test_a_lower_price_is_shown_with_both_sums_and_both_sources(page, _with_stockholm):  # noqa: F811
    euro = Currency.objects.get(code="EUR")
    CountryCurrency.objects.filter(country__iso2="SE").update(currency=euro)
    prices = TypicalPrice.objects.filter(city_ref__slug="stockholm")
    prices.exclude(category="coffee").delete()
    prices.update(currency=euro, amount_low="1.50", amount_high="2.50")

    _response, text = _convert(page)
    plain = text.replace("\u2060", "").replace("\u00a0", " ")

    assert 'data-look-next-reason="lower-price"' in text
    assert "A coffee costs less: 1.50\u20132.50 EUR there, 3\u20135 EUR in Helsinki." in plain
    block = text.partition("data-look-next ")[2].partition("</section>")[0]
    assert block.count('href="https://example.com/prices"') == 2


def test_no_block_without_an_honest_reason(page):  # noqa: F811
    for query in (
        {"destination_country": "JP", "destination_currency": "JPY"},
        {"destination_country": "", "destination_currency": "EUR"},
        {"destination_country": "PL", "destination_currency": "PLN"},
    ):
        response, text = _convert(page, **query)
        assert response.status_code == 200
        assert "data-look-next" not in text


def test_the_conversion_survives_when_suggestions_fail(page, monkeypatch, _with_stockholm):  # noqa: F811
    def broken(**_kwargs):
        raise DatabaseError("test")

    monkeypatch.setattr("apps.exchange.web.look_next.priced_cities", broken)
    response, text = _convert(page)

    assert response.status_code == 200
    assert "data-look-next" not in text
    assert "data-conversion-next-steps" in text
