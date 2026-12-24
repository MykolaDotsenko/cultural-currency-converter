"""Build the reviewed money-history dataset used by the time machine.

The script never downloads anything. A maintainer fetches the open files named in
``SOURCES``, reviews them, then runs::

    python scripts/build_money_history.py --cpi cpi.csv --fx monthly.csv \
        --burger-old big-mac-historical-source-data.csv --burger-new big-mac-source-data-v2.csv \
        --gdp gdp.csv --population population.csv --retrieved 2026-12-22

Rounding, the year selection and the sanity checks below are the only transformations.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "apps/culture/data/money_history.json"

COUNTRIES = {
    "AU": ("AUS", "Australia"),
    "CA": ("CAN", "Canada"),
    "CH": ("CHE", "Switzerland"),
    "CN": ("CHN", "China"),
    "CZ": ("CZE", None),
    "DE": ("DEU", "Germany"),
    "DK": ("DNK", "Denmark"),
    "ES": ("ESP", "Spain"),
    "FI": ("FIN", "Finland"),
    "FR": ("FRA", "France"),
    "GB": ("GBR", "United Kingdom"),
    "IN": ("IND", "India"),
    "IT": ("ITA", "Italy"),
    "JP": ("JPN", "Japan"),
    "KR": ("KOR", "South Korea"),
    "MX": ("MEX", "Mexico"),
    "NL": ("NLD", "Netherlands"),
    "NO": ("NOR", "Norway"),
    "NZ": ("NZL", "New Zealand"),
    "PL": ("POL", "Poland"),
    "PT": ("PRT", "Portugal"),
    "SE": ("SWE", "Sweden"),
    "SG": ("SGP", "Singapore"),
    "TH": ("THA", "Thailand"),
    "TR": ("TUR", None),
    "UA": ("UKR", None),
    "US": ("USA", None),
    "ZA": ("ZAF", "South Africa"),
}
EURO_COUNTRIES = ("DE", "ES", "FI", "FR", "IT", "NL", "PT")
# The Czech koruna began in February 1993; the index before it describes Czechoslovak money.
# The hryvnia replaced the karbovanets in September 1996, so 1997 is its first full year.
FIRST_YEAR = {"CZ": 1993, "UA": 1997}
# China ran an official and a market rate side by side until 1 January 1994, so the official one
# would misstate both exchanged sums and income in yuan before that year.
FIRST_RATE_YEAR = {"CN": 1994}
# The Economist's Indian price is a chicken burger, not a Big Mac.
NO_BURGER = frozenset({"IN"})
EURO_FIRST_CASH_YEAR = 2002

SOURCES = {
    "cpi": "https://raw.githubusercontent.com/datasets/cpi/main/data/cpi.csv",
    "fx": "https://raw.githubusercontent.com/datasets/exchange-rates/main/data/monthly.csv",
    "gdp": "https://raw.githubusercontent.com/datasets/gdp/main/data/gdp.csv",
    "population": "https://raw.githubusercontent.com/datasets/population/main/data/population.csv",
    "burger_old": (
        "https://raw.githubusercontent.com/TheEconomist/big-mac-data/master/source-data/"
        "big-mac-historical-source-data.csv"
    ),
    "burger_new": (
        "https://raw.githubusercontent.com/TheEconomist/big-mac-data/master/source-data/"
        "big-mac-source-data-v2.csv"
    ),
}


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _significant(value: float, digits: int = 6) -> float:
    return float(f"{value:.{digits}g}")


def build_price_index(path: Path) -> dict[str, dict[str, float]]:
    values: dict[str, dict[int, float]] = defaultdict(dict)
    for row in _rows(path):
        if row["CPI"]:
            values[row["Country Code"]][int(row["Year"])] = float(row["CPI"])
    result = {}
    for iso2, (iso3, _name) in COUNTRIES.items():
        series = values[iso3]
        years = sorted(year for year in series if year >= FIRST_YEAR.get(iso2, 0))
        if not years or years != list(range(years[0], years[-1] + 1)):
            raise SystemExit(f"{iso3}: the price index has gaps")
        if any(value <= 0 for value in series.values()):
            raise SystemExit(f"{iso3}: the price index has a non-positive value")
        result[iso2] = {str(year): _significant(series[year]) for year in years}
    return result


def build_exchange_rates(path: Path) -> dict[str, dict[str, float]]:
    """Average the monthly rates of complete years; units of the money in use per US dollar."""

    months: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in _rows(path):
        if row["Exchange rate"]:
            months[row["Country"]][int(row["Date"][:4])].append(float(row["Exchange rate"]))

    def averages(label: str) -> dict[int, float]:
        return {
            year: _significant(sum(rates) / 12)
            for year, rates in sorted(months[label].items())
            if len(rates) == 12
        }

    result = {}
    for iso2, (_iso3, label) in COUNTRIES.items():
        if label is None:
            continue
        first = FIRST_RATE_YEAR.get(iso2, 0)
        series = {year: rate for year, rate in averages(label).items() if year >= first}
        if iso2 in EURO_COUNTRIES:
            series = {year: rate for year, rate in series.items() if year < EURO_FIRST_CASH_YEAR}
            series |= {
                year: rate
                for year, rate in averages("Euro").items()
                if year >= EURO_FIRST_CASH_YEAR
            }
        if series:
            result[iso2] = {str(year): rate for year, rate in series.items()}
    return result


def build_income(gdp: Path, population: Path) -> dict[str, dict[str, float]]:
    """GDP per person and year in current US dollars, for the years both files cover."""

    def values(path: Path) -> dict[tuple[str, int], float]:
        return {
            (row["Country Code"], int(row["Year"])): float(row["Value"])
            for row in _rows(path)
            if row["Value"]
        }

    output, people = values(gdp), values(population)
    return {
        iso2: {
            str(year): _significant(output[code, year] / people[code, year])
            for code, year in sorted(output)
            if code == iso3 and (code, year) in people
        }
        for iso2, (iso3, _name) in COUNTRIES.items()
    }


def build_burger_prices(old: Path, new: Path) -> dict[str, dict[str, list[object]]]:
    """Keep the last published price of each year in the money used that year."""

    prices: dict[str, dict[int, tuple[str, float, str]]] = defaultdict(dict)
    for row in [*_rows(old), *_rows(new)]:
        if not row["local_price"]:
            continue
        day = row["date"][:10]
        year = int(day[:4])
        known = prices[row["iso_a3"]].get(year)
        if known is None or known[0] < day:
            prices[row["iso_a3"]][year] = (day, float(row["local_price"]), row["currency_code"])

    result: dict[str, dict[str, list[object]]] = {}
    for iso2, (iso3, _name) in COUNTRIES.items():
        if iso2 in NO_BURGER:
            continue
        series = {}
        for year, (day, price, code) in sorted(prices[iso3].items()):
            if iso2 in EURO_COUNTRIES and (code == "EUR") != (year >= EURO_FIRST_CASH_YEAR):
                continue
            series[year] = [day, price, "country"]
        if iso2 in EURO_COUNTRIES:
            for year, (day, price, _code) in prices["EUZ"].items():
                if year >= EURO_FIRST_CASH_YEAR and year not in series:
                    series[year] = [day, price, "euro_area"]
        result[iso2] = {str(year): series[year] for year in sorted(series)}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cpi", "fx", "gdp", "population", "burger-old", "burger-new"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--retrieved", required=True, help="ISO date the files were downloaded")
    options = parser.parse_args()
    files = {
        "cpi": options.cpi,
        "fx": options.fx,
        "gdp": options.gdp,
        "population": options.population,
        "burger_old": options.burger_old,
        "burger_new": options.burger_new,
    }
    payload = {
        "schema": 1,
        "retrieved": options.retrieved,
        "files": {
            key: {"url": SOURCES[key], "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for key, path in files.items()
        },
        "price_index": build_price_index(options.cpi),
        "exchange_rates": build_exchange_rates(options.fx),
        "income_usd": build_income(options.gdp, options.population),
        "burger_prices": build_burger_prices(options.burger_old, options.burger_new),
    }
    lines = json.dumps(payload, indent=1, sort_keys=True)
    OUTPUT.write_text(lines + "\n", encoding="utf-8")
    sys.stdout.write(f"wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
