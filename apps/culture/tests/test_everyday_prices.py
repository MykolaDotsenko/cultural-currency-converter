from __future__ import annotations

import importlib
import json
from decimal import Decimal
from io import StringIO

import pytest
from django.apps import apps as django_apps
from django.core.management import call_command

from apps.countries.models import City
from apps.culture.everyday_prices import (
    EVERYDAY_CATEGORIES,
    REVIEWED_FILE,
    STATISTICS_FILE,
    EverydayLoad,
    everyday_cities,
    everyday_price_gaps,
    load_everyday_prices,
)
from apps.culture.models import TypicalPrice, TypicalPriceConfidence, TypicalPriceSourceClass

# What one bag holds, in litres, kilograms and pieces.
BASKET = {"milk": Decimal(1), "bread": Decimal("0.5"), "rice": Decimal(1), "eggs": Decimal(12)}
STATISTICS = json.loads(STATISTICS_FILE.read_text(encoding="utf-8"))


@pytest.fixture
def places(db):
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())


def _price(country: str, category: str, city: str = "") -> TypicalPrice:
    return TypicalPrice.objects.get(
        country__iso2=country,
        category=category,
        **({"city_ref__slug": city} if city else {"city_ref": None}),
    )


def test_every_country_has_each_price_or_a_reason(places):
    priced = set(
        TypicalPrice.objects.filter(category__in=EVERYDAY_CATEGORIES).values_list(
            "country__iso2", "category"
        )
    )
    explained = {(gap.country_code, gap.category) for gap in everyday_price_gaps()}
    countries = set(City.objects.filter(is_active=True).values_list("country__iso2", flat=True))

    assert priced & explained == set()
    assert priced | explained == {(code, str(k)) for code in countries for k in EVERYDAY_CATEGORIES}
    assert {code for code, kind in priced if kind == "burger"} == countries
    assert all(len(gap.reason) > 20 for gap in everyday_price_gaps())


def test_every_price_names_its_source_and_licence(places):
    for row in STATISTICS["prices"]:
        assert row["licence"] and row["source_url"].startswith("https://"), row
    for price in TypicalPrice.objects.filter(category__in=EVERYDAY_CATEGORIES):
        price.full_clean()
        assert price.source_name and price.source_url.startswith("https://"), price
        assert "numbeo" not in f"{price.source_name} {price.source_url} {price.notes}".lower()
    burger = _price("FI", "burger")
    assert burger.source_class == TypicalPriceSourceClass.CURATED_FACTUAL
    assert burger.confidence == TypicalPriceConfidence.MEDIUM
    assert _price("GB", "casual_meal").source_class == TypicalPriceSourceClass.AUTHORITATIVE


def test_each_basket_can_be_worked_out_again():
    baskets = [row for row in STATISTICS["prices"] if row["category"] == "groceries"]
    assert len(baskets) == 13
    for row in baskets:
        total = sum(
            Decimal(part["price"]) / Decimal(part["holds"]) * BASKET[thing]
            for thing, part in row["parts"].items()
        )
        assert row["parts"].keys() == BASKET.keys()
        amount = Decimal(row["amount_low"])
        assert total.quantize(amount) == pytest.approx(amount, abs=Decimal("0.01")), row["country"]


def test_prices_stand_where_they_were_observed(places):
    assert _price("GB", "coffee").amount_high == Decimal("3.49")
    assert _price("JP", "casual_meal", "tokyo").amount_low == Decimal(624)
    assert _price("JP", "casual_meal", "kyoto").amount_low == Decimal(804)
    assert _price("JP", "coffee", "osaka").amount_low == Decimal(345)
    assert _price("JP", "casual_meal", "fukuoka").amount_high == Decimal(1607)
    assert _price("JP", "coffee", "sapporo").amount_low == Decimal(415)
    assert _price("JP", "transit", "hiroshima").amount_low == Decimal(240)
    assert _price("UA", "transit", "kyiv").amount_low == Decimal(30)
    assert _price("CZ", "transit", "prague").amount_high == Decimal(39)
    # A country average never pretends to come from its city.
    assert not TypicalPrice.objects.filter(city_ref__slug="london", category="coffee").exists()
    assert set(everyday_cities()) == {
        f"{city.country.iso2}:{city.slug}" for city in City.objects.select_related("country")
    }


def test_loading_again_repairs_rows_and_leaves_other_sources_alone(places):
    total = TypicalPrice.objects.filter(category__in=EVERYDAY_CATEGORIES).count()
    TypicalPrice.objects.filter(country__iso2="GB", category="coffee").update(amount_low=1)
    _price("GB", "casual_meal").delete()
    rows = len(STATISTICS["prices"]) + len(json.loads(REVIEWED_FILE.read_text())["fares"])

    assert load_everyday_prices() == EverydayLoad(created=1, existing=rows - 1)
    assert _price("GB", "coffee").amount_low == Decimal("3.12")
    assert TypicalPrice.objects.filter(category__in=EVERYDAY_CATEGORIES).count() == total


def test_the_report_explains_a_missing_price(places):
    out = StringIO()
    call_command("report_city_coverage", country="FI", city="helsinki", stdout=out)

    assert "no coffee price: Its statistical office" in out.getvalue()
    assert "no burger price:" not in out.getvalue()


def test_an_update_removes_the_prices_we_may_not_use(places):
    kept = TypicalPrice.objects.count()
    london = City.objects.select_related("country").get(slug="london")
    old = _price("GB", "coffee")
    old.pk, old.city_ref, old.label = None, london, "Cappuccino"
    old.source_name, old.source_url = "Numbeo · London", "https://www.numbeo.com/x"
    old.save()

    migration = importlib.import_module("apps.culture.migrations.0013_remove_numbeo_prices")
    migration.remove_numbeo_prices(django_apps, None)

    assert TypicalPrice.objects.count() == kept
    assert not TypicalPrice.objects.filter(source_url__contains="numbeo").exists()
