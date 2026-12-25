"""Average pay before tax for an hour of full-time work, by country and year.

One definition for every country, from two OECD tables (ADR-037). It describes people who work in
that country. Nothing here is a visitor's pay, take-home pay or income per person.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "hourly_pay.json"
SOURCE_NAME = "OECD, Average annual wages and usual weekly hours"
SOURCE_URL = "https://www.oecd.org/en/data/indicators/average-annual-wages.html"
_WEEKS = 52
# The OECD notes that these two report the hours people worked, not the hours they usually work.
HOURS_WORKED = frozenset({"KR", "MX"})


@dataclass(frozen=True, slots=True)
class HourlyPay:
    country_code: str
    currency_code: str
    year: int
    amount: Decimal
    # The same pay for a whole year, as the OECD publishes it.
    a_year: Decimal
    # Japan and Korea count the hours of everyone who works full time, not of employees alone.
    hours_of_everyone: bool


@dataclass(frozen=True, slots=True)
class PayTable:
    by_country: dict[str, dict[int, HourlyPay]]
    # Countries whose prices and pay change so fast that figures of different years mislead.
    too_fast: frozenset[str]

    def newest(self, country_code: str) -> HourlyPay | None:
        years = self.by_country.get(country_code, {})
        return years[max(years)] if years else None

    def of_year(self, country_code: str, year: int) -> HourlyPay | None:
        return self.by_country.get(country_code, {}).get(year)


@lru_cache(maxsize=1)
def load_hourly_pay() -> PayTable:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return PayTable(
        by_country={
            code: {
                int(year): HourlyPay(
                    country_code=code,
                    currency_code=row["currency"],
                    year=int(year),
                    amount=Decimal(wage) / (_WEEKS * Decimal(hours)),
                    a_year=Decimal(wage),
                    hours_of_everyone=row["hours_of"] == "everyone",
                )
                for year, (wage, hours) in row["years"].items()
            }
            for code, row in payload["countries"].items()
        },
        too_fast=frozenset(code for code, reason in payload["gaps"].items() if reason == "fast"),
    )
