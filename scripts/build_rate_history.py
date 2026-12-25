"""Build the reviewed yearly exchange rates behind ``/rates/``.

The script never downloads anything. A maintainer saves one answer of the World Bank API::

    https://api.worldbank.org/v2/country/ARE;AUS;…/indicator/PA.NUS.FCRF?format=json&per_page=5000

reviews it, then runs::

    python scripts/build_rate_history.py --rates rates.json --retrieved 2026-12-25

The source counts every year in the money a country uses today, with one exception: before 1999 the
countries of the euro are in their own old money. Those years are divided by the official fixed
rate, so that one row never changes its unit. Rounding and the first years below are the only other
changes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "apps/culture/data/rate_history.json"
SOURCE = "https://data.worldbank.org/indicator/PA.NUS.FCRF"

# The first year we can answer for, where it is not the first year of the source.
FIRST_YEAR = {
    # Dirham, real, koruna and hryvnia: the first full year of the money itself.
    "AE": 1974,
    "BR": 1995,
    "CZ": 1993,
    "UA": 1997,
    # An official and a market rate ran side by side until 1 January 1994.
    "CN": 1994,
    # Until 1990 the state set several rates at once, far from what the money was worth.
    "PL": 1990,
}
COUNTRIES = [
    "AE",
    "AU",
    "BR",
    "CA",
    "CH",
    "CN",
    "CZ",
    "DE",
    "DK",
    "ES",
    "FI",
    "FR",
    "GB",
    "ID",
    "IN",
    "IT",
    "JP",
    "KR",
    "MX",
    "NL",
    "NO",
    "NZ",
    "PL",
    "PT",
    "SE",
    "SG",
    "TH",
    "TR",
    "UA",
    "US",
    "ZA",
]
# Units of the old money in one euro (Council Regulation 2866/98).
EURO = {
    "DE": 1.95583,
    "ES": 166.386,
    "FI": 5.94573,
    "FR": 6.55957,
    "IT": 1936.27,
    "NL": 2.20371,
    "PT": 200.482,
}
EURO_FIRST_YEAR = 1999


def build_rates(path: Path) -> dict[str, dict[str, float]]:
    pages, rows = json.loads(path.read_text(encoding="utf-8"))
    if pages["pages"] != 1:
        raise SystemExit("Save the whole answer on one page.")
    found: dict[str, dict[int, float]] = {code: {} for code in COUNTRIES}
    for row in rows:
        code, year = row["country"]["id"], int(row["date"])
        if row["value"] is None or year < FIRST_YEAR.get(code, 0):
            continue
        value = float(row["value"])
        if code in EURO and year < EURO_FIRST_YEAR:
            value /= EURO[code]
        found[code][year] = value
    for code, series in found.items():
        years = sorted(series)
        if not years or years != list(range(years[0], years[-1] + 1)):
            raise SystemExit(f"{code}: the rates have gaps")
        if min(series.values()) <= 0:
            raise SystemExit(f"{code}: a rate is not positive")
    return {
        code: {str(year): float(f"{series[year]:.6g}") for year in sorted(series)}
        for code, series in found.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rates", type=Path, required=True)
    parser.add_argument("--retrieved", required=True, help="ISO date the file was downloaded")
    options = parser.parse_args()
    payload = {
        "schema": 1,
        "retrieved": options.retrieved,
        "source": {
            "url": SOURCE,
            "licence": "CC BY 4.0",
            "sha256": hashlib.sha256(options.rates.read_bytes()).hexdigest(),
        },
        "per_dollar": build_rates(options.rates),
    }
    OUTPUT.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    sys.stdout.write(f"wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
