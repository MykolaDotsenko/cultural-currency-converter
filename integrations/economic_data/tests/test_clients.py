from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import patch

from integrations.economic_data.eurostat import parse_eurostat_hicp
from integrations.economic_data.world_bank import (
    WORLD_BANK_INFLATION,
    WORLD_BANK_PRICE_LEVEL,
    WorldBankEconomicClient,
    parse_world_bank_indicator,
)


def test_world_bank_parser_selects_latest_non_null_observation():
    payload = [
        {"page": 1, "pages": 1, "total": 3},
        [
            {
                "countryiso3code": "FIN",
                "date": "2025",
                "value": 1.8,
                "obs_status": "",
            },
            {
                "countryiso3code": "FIN",
                "date": "2024",
                "value": 1.2,
                "obs_status": "",
            },
            {
                "countryiso3code": "FIN",
                "date": "2023",
                "value": None,
                "obs_status": "",
            },
        ],
    ]

    observation = parse_world_bank_indicator(
        payload,
        indicator_code=WORLD_BANK_INFLATION,
        country_code="FIN",
        retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        source_url="https://api.worldbank.org/v2/country/fin/indicator/FP.CPI.TOTL.ZG",
    )

    assert observation is not None
    assert observation.country_code == "FIN"
    assert observation.indicator == "inflation_yoy"
    assert observation.value == Decimal("1.8")
    assert observation.period_start.isoformat() == "2025-01-01"
    assert observation.unit == "percent"


def test_world_bank_price_level_has_explicit_us_benchmark():
    payload = [
        {"page": 1, "pages": 1, "total": 1},
        [
            {
                "countryiso3code": "JPN",
                "date": "2025",
                "value": 69.05,
                "obs_status": "F",
            }
        ],
    ]

    observation = parse_world_bank_indicator(
        payload,
        indicator_code=WORLD_BANK_PRICE_LEVEL,
        country_code="JPN",
        retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        source_url="https://api.worldbank.org/v2/country/jpn/indicator/PA.NUS.PRVT.PLI",
    )

    assert observation is not None
    assert observation.indicator == "price_level_index"
    assert observation.value == Decimal("69.05")
    assert observation.benchmark_label == "United States = 100"
    assert observation.observation_status == "estimate"


def test_eurostat_jsonstat_parser_selects_latest_month():
    payload = {
        "id": ["freq", "unit", "coicop18", "geo", "time"],
        "size": [1, 1, 1, 1, 3],
        "dimension": {
            "freq": {"category": {"index": {"M": 0}}},
            "unit": {"category": {"index": {"RCH_A": 0}}},
            "coicop18": {"category": {"index": {"TOTAL": 0}}},
            "geo": {"category": {"index": {"FI": 0}}},
            "time": {
                "category": {
                    "index": {
                        "2026-07": 0,
                        "2026-08": 1,
                        "2026-09": 2,
                    }
                }
            },
        },
        "value": [0.2, 0.3, 0.5],
    }

    observation = parse_eurostat_hicp(
        payload,
        country_code="FI",
        retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
        source_url="https://ec.europa.eu/eurostat/api/example",
    )

    assert observation is not None
    assert observation.indicator == "inflation_yoy"
    assert observation.value == Decimal("0.5")
    assert observation.period_start.isoformat() == "2026-09-01"
    assert observation.frequency == "monthly"


def test_eurostat_answers_nothing_for_a_country_outside_the_dataset():
    payload = {
        "id": ["freq", "unit", "coicop18", "geo", "time"],
        "size": [1, 1, 1, 0, 3],
        "dimension": {},
        "value": {},
    }

    assert (
        parse_eurostat_hicp(
            payload,
            country_code="AE",
            retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
            source_url="https://ec.europa.eu/eurostat/api/example",
        )
        is None
    )


def test_world_bank_asks_once_for_each_indicator_and_links_a_readable_page():
    def row(code, value):
        return {"countryiso3code": code, "date": "2025", "value": value}

    with patch.object(
        WorldBankEconomicClient,
        "_fetch_json",
        return_value=[{"page": 1}, [row("FIN", 1.5), row("JPN", 3.2), row("USA", None)]],
    ) as fetch:
        observations = WorldBankEconomicClient().fetch_countries(
            {"JPN": "JP", "FIN": "FI", "USA": "US"}
        )

    assert fetch.call_count == 2
    assert "/country/fin;jpn;usa/indicator/" in fetch.call_args.args[0]
    assert [(item.country_code, item.indicator) for item in observations] == [
        ("FIN", "inflation_yoy"),
        ("JPN", "inflation_yoy"),
        ("FIN", "price_level_index"),
        ("JPN", "price_level_index"),
    ]
    assert observations[1].source_url == (
        "https://data.worldbank.org/indicator/FP.CPI.TOTL.ZG?locations=JP"
    )
