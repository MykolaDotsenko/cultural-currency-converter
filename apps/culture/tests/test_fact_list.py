from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.template.loader import render_to_string

from apps.culture.economic import EconomicMetricContext
from apps.culture.fact_list import build_economic_facts, build_holiday_facts
from apps.culture.presentation import economic_metric_component


def _metric(indicator: str, value: str, source: str) -> dict[str, object]:
    return economic_metric_component(
        EconomicMetricContext(
            indicator=indicator,
            value=Decimal(value),
            unit="percent",
            benchmark_label="United States = 1" if indicator == "price_level_ratio" else "",
            period_start=date(2026, 10, 1),
            frequency="monthly",
            observation_status="final",
            source=source.lower(),
            source_name=source,
            source_url=f"https://example.test/{source.lower()}",
            source_dataset="prices",
        )
    )


def _holiday(name: str, *, today: bool = False) -> dict[str, object]:
    return {
        "name": name,
        "date": "1 Jan 2027",
        "is_today": today,
        "types": "",
        "source_name": "Nager.Date",
        "source_url": "https://date.nager.at/",
    }


def test_official_figures_say_what_when_and_from_whom():
    facts = build_economic_facts(
        {
            "inflation": _metric("inflation_yoy", "2.94", "OECD"),
            "price_level": _metric("price_level_ratio", "0.634", "Eurostat"),
        }
    )

    assert facts is not None
    assert [(row["label"], row["note"], row["value"]) for row in facts["rows"]] == [
        ("Change in prices over a year", "Consumer prices, Oct 2026", "2.9%"),
        ("Price level", "United States = 1, Oct 2026", "0.63"),
    ]
    assert [source["covers"] for source in facts["sources"]] == [
        "Change in prices over a year",
        "Price level",
    ]


def test_holidays_share_one_source_line_and_mark_today():
    facts = build_holiday_facts(
        {"today": [_holiday("Today Day", today=True)], "upcoming": [_holiday("New Year's Day")]}
    )
    html = render_to_string("components/culture/fact_list.html", {"facts": facts})

    assert [row["note"] for row in facts["rows"]] == ["Today", ""]
    assert html.count("https://date.nager.at/") == 1
    assert "Source:" in html
    assert html.count("<small>") == 1


def test_nothing_published_gives_no_list():
    assert build_economic_facts(None) is None
    assert build_economic_facts({"inflation": None, "price_level": None}) is None
    assert build_holiday_facts(None) is None
    assert build_holiday_facts({"today": [], "upcoming": []}) is None
