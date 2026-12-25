from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.accounts.models import BudgetPreset
from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.culture.models import CulturalProfile, TypicalPrice, TypicalPriceCategory
from apps.culture.services import PurchaseEquivalent, TypicalPriceContext
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, RateQuote
from apps.exchange.providers.base import FxProviderUnavailable
from apps.exchange.usual_day import DAY_ITEMS, DayDifference, DayPlace, UsualDay, price_day

_PLACES = {
    # city: (country, currency, minor units, {category: (low, high)})
    "helsinki": ("FI", "FIN", "Finland", "EUR", 2),
    "tokyo": ("JP", "JPN", "Japan", "JPY", 0),
    "warsaw": ("PL", "POL", "Poland", "PLN", 2),
}
_PRICES = {
    "helsinki": {
        "coffee": (3, 5),
        "casual_meal": (14, 25),
        # The same sums, so that a day with a burger costs what it did with a meal.
        "burger": (14, 25),
        "transit": (3, 4),
        "groceries": (6, 14),
    },
    "tokyo": {
        "coffee": (300, 900),
        "casual_meal": (800, 2000),
        "burger": (800, 2000),
        "transit": (180, 320),
    },
    "warsaw": {
        "coffee": (12, 20),
        "casual_meal": (35, 60),
        # The same sums, so that a day with a burger costs what it did with a meal.
        "burger": (35, 60),
        "transit": (4, 5),
        "groceries": (20, 40),
    },
}
_RATES = {"JPY": Decimal("174.5"), "PLN": Decimal("4.25")}


class Gateway:
    def __init__(self, failing: str = "") -> None:
        self.failing = failing

    def get_many(self, base, quotes, policy, *, now):
        return {
            quote: self.get(base, quote, policy, now=now)
            for quote in quotes
            if quote != self.failing
        }

    def stored(self, base, quote, policy, *, now):
        return None

    def get(self, base, quote, policy, *, now):
        if quote == self.failing:
            raise FxProviderUnavailable("test")
        rate = _RATES[quote] if base == "EUR" else 1 / _RATES[base]
        return (
            RateQuote(
                base_currency=base,
                quote_currency=quote,
                rate=rate,
                requested_date=None,
                effective_date=timezone.localdate(),
                fetched_at=now,
                provider_policy=DEFAULT_SOURCE_POLICY,
                provider_keys=("ecb",),
                historical=False,
            ),
            False,
        )


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def priced_places(db):
    today = timezone.localdate()
    for slug, (iso2, iso3, name, code, minor) in _PLACES.items():
        currency = Currency.objects.create(code=code, name=code, minor_units=minor)
        country = Country.objects.create(iso2=iso2, iso3=iso3, name=name)
        CountryCurrency.objects.create(
            country=country, currency=currency, is_primary=True, source="test"
        )
        CulturalProfile.objects.create(
            country=country,
            summary="Cards are common.",
            source_name="Example",
            source_url="https://example.com/",
            verified_at=timezone.now(),
            is_published=True,
        )
        city = City.objects.create(country=country, slug=slug, name=slug.title())
        for category, (low, high) in _PRICES[slug].items():
            TypicalPrice.objects.create(
                country=country,
                city_ref=city,
                city=city.name,
                currency=currency,
                category=TypicalPriceCategory(category),
                label=category,
                amount_low=low,
                amount_high=high,
                source_url="https://example.com/prices",
                source_name="Example",
                observed_at=today - timedelta(days=3),
                verified_at=timezone.now(),
                confidence="medium",
                is_published=True,
            )


@pytest.fixture
def page(client, monkeypatch, priced_places):
    def _page(name="usual_day", failing="", **query):
        monkeypatch.setattr(
            "apps.exchange.views.build_latest_quote_gateway", lambda: Gateway(failing)
        )
        response = client.get(reverse(name), query)
        return response, " ".join(response.content.decode(errors="replace").split())

    return _page


def test_every_part_of_a_day_is_a_known_kind_of_price():
    assert {item.category for item in DAY_ITEMS} <= set(TypicalPriceCategory.values)


def test_the_first_answer_needs_no_typing(page):
    response, text = page()

    assert response.status_code == 200
    day = response.context["usual_day"]
    # Two coffees, a meal and two rides: 6+14+6 to 10+25+8 euros at home.
    assert day["home"]["total"] == "26\u201343 EUR"
    # 600+800+360 to 1800+2000+640 yen, about 10 to 25 euros.
    assert day["there"]["local_total"] == "1760\u20134440 JPY"
    assert day["there"]["total"] == "10\u201325 EUR"
    assert "no hotel, rent or shopping" in text


def test_both_sides_always_hold_the_same_lines(page):
    response, text = page(there="JP", coffee=1, lunch=0, rides=0, groceries=1)

    day = response.context["usual_day"]
    assert [line["label"] for line in day["lines"]] == ["a coffee"]
    assert "Bags of groceries are left out everywhere: we have no checked price in" in text
    assert day["home"]["total"] == "3\u20135 EUR"


def test_a_city_without_a_rate_keeps_its_own_money_and_makes_no_comparison(page):
    response, text = page(there="JP", failing="JPY")

    there = response.context["usual_day"]["there"]
    assert response.status_code == 200
    assert there["total"].endswith("JPY")
    assert "No exchange rate right now" in there["difference"]
    assert "costs less than" not in text


def test_buttons_change_one_count_without_javascript(page, client):
    response, _ = page(home="FI:helsinki", there="JP:tokyo", coffee=2, lunch=1, step="coffee:more")

    assert response.status_code == 302
    assert "coffee=3" in response["Location"]
    assert "lunch=1" in response["Location"]
    assert "step" not in response["Location"]


def test_more_cities_are_listed_and_each_opens_line_by_line(page):
    response, _ = page(home="FI:helsinki", there="JP:tokyo", also=["PL:warsaw"], coffee=1)

    also = response.context["usual_day"]["also"]
    assert [place["name"] for place in also] == ["Warsaw"]
    assert "there=PL%3Awarsaw" in also[0]["beside_url"]


@pytest.mark.parametrize(
    "query",
    [
        {"home": "FI:helsinki", "there": "FI:helsinki", "coffee": 1},
        {"home": "FI:helsinki", "there": "JP:tokyo", "coffee": 99},
        {"home": "FI:helsinki", "there": "JP:tokyo", "coffee": 0, "lunch": 0, "rides": 0},
    ],
)
def test_a_day_that_cannot_be_priced_says_what_to_fix(page, query):
    response, text = page(**query)

    assert response.status_code == 422
    assert "Check your day" in text


def test_the_day_can_be_saved_as_a_picture(page):
    response, _ = page("usual_day_picture", home="FI:helsinki", there="JP:tokyo", coffee=2)

    assert response["Content-Type"] == "image/jpeg"
    assert Image.open(BytesIO(response.content)).size == (1200, 630)


def test_saving_the_day_keeps_counts_only_and_needs_an_account(client, page):
    page()
    data = {"home": "FI:helsinki", "there": "JP:tokyo", "coffee": 3, "lunch": 1, "rides": 0}
    assert client.post(reverse("save_usual_day"), data).status_code == 302
    assert not BudgetPreset.objects.exists()

    user = get_user_model().objects.create_user(username="day", password="StrongPass-482!")
    client.force_login(user)
    response = client.post(reverse("save_usual_day"), data)

    assert response.status_code == 302
    preset = BudgetPreset.objects.get(user=user)
    assert preset.name == "My usual day"
    # A second save replaces the first instead of piling up presets.
    client.post(reverse("save_usual_day"), data | {"coffee": 1})
    assert BudgetPreset.objects.filter(user=user).count() == 1


def test_a_conversion_prices_the_starting_day_with_its_own_rate(page):
    response, text = page(
        "converter",
        convert=1,
        amount="600",
        source_country="FI",
        source_currency="EUR",
        destination_country="JP",
        destination_currency="JPY",
        destination_city_slug="tokyo",
    )

    assert response.status_code == 200
    assert "One ordinary day, here and there" in text
    assert "10\u201325 EUR" in text
    assert reverse("money_feel") in text
    assert "Take this trip in 1971" in text


def test_guides_and_explore_lead_to_the_day(client, page):
    page()
    guide = client.get(reverse("country_money_profile", args=("JP",))).content.decode()
    city = client.get(reverse("city_money_profile", args=("JP", "tokyo"))).content.decode()
    explore = client.get(reverse("explore")).content.decode()

    for html in (guide, city):
        assert f"{reverse('usual_day')}?there=JP" in html
        assert f"{reverse('money_feel')}?there=JP" in html
    for name in ("usual_day", "money_feel", "trip_in_year", "family_sum"):
        assert f'href="{reverse(name)}' in explore


@pytest.mark.parametrize(
    ("home", "there", "expected"),
    [
        # 26 and 26 on the page: too close to call either day dearer.
        ((26, 43), (10, 25.9), DayDifference.OVERLAP),
        ((26, 43), (10, 20), DayDifference.LOWER),
        ((26, 43), (44, 60), DayDifference.OVERLAP),
        ((26, 43), (50, 60), DayDifference.HIGHER),
    ],
)
def test_a_verdict_needs_a_gap_people_can_see(home, there, expected):
    def place(name, prices):
        row = TypicalPriceContext(
            category="coffee",
            label="Coffee",
            city=name,
            country_name="Finland",
            currency_minor_units=2,
            equivalent=PurchaseEquivalent(Decimal(1), Decimal(1), ""),
            amount_low=Decimal(str(prices[0])),
            amount_high=Decimal(str(prices[1])),
            currency_code="EUR",
            source_name="Example",
            source_url="https://example.com/",
            observed_at=timezone.localdate(),
            confidence="medium",
            source_class="curated_factual",
        )
        return DayPlace(
            token=name,
            name=name,
            country_code="FI",
            country_name="Finland",
            currency_code="EUR",
            minor_units=2,
            prices={"coffee": row},
            units_per_home=Decimal(1),
        )

    priced = price_day(UsualDay(coffee=1), place("A", home), [place("B", there)])

    assert priced is not None
    assert priced.difference(priced.others[0]) is expected


def test_the_first_day_counts_only_what_both_cities_have_a_price_for(page):
    TypicalPrice.objects.filter(category="coffee", city_ref__slug=next(iter(_PLACES))).delete()

    response, _text = page()

    first = response.context["form"].data
    assert first["coffee"] == "0"
    assert int(first["rides"]) > 0
    # A person who asks for coffee still gets the honest answer that there is no price.
    asked, _text = page(coffee="2", rides="2")
    assert asked.context["form"].data["coffee"] == "2"
