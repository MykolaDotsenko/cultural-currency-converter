"""Build the pay figures behind "What it costs in working time" from two OECD tables.

The script never downloads anything. A maintainer reads the OECD terms, saves the two files named in
``RAW_FILES`` into one folder, reviews them, then runs::

    python scripts/build_hourly_pay.py --raw folder --retrieved 2026-12-24

One definition serves every country: the average annual wage before tax of an employee, converted to
full time, and the usual weekly hours of a full-time employee. Income per person is never used as
pay (ADR-025, ADR-037).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "apps/culture/data/hourly_pay.json"
_API = "https://sdmx.oecd.org/public/rest/data/OECD.ELS.SAE,"
RAW_FILES = {
    "wage.csv": f"{_API}DSD_EARNINGS@AV_AN_WAGE,1.0/all?startPeriod=2002&format=csvfilewithlabels",
    "hours.csv": f"{_API}DSD_HW@DF_AVG_USL_WK_WKD,1.0/all?startPeriod=2002&format=csvfile",
}
LICENCE = (
    "OECD Terms and Conditions: data may be used for any purpose, including commercial use, "
    "when the OECD dataset is named"
)
# Before 2002 half of these countries paid in a currency that is gone.
FIRST_YEAR = 2002
COUNTRIES = {
    "AU": "AUS", "CA": "CAN", "CH": "CHE", "CZ": "CZE", "DE": "DEU", "DK": "DNK", "ES": "ESP",
    "FI": "FIN", "FR": "FRA", "GB": "GBR", "IT": "ITA", "JP": "JPN", "KR": "KOR", "MX": "MEX",
    "NL": "NLD", "NO": "NOR", "NZ": "NZL", "PL": "POL", "PT": "PRT", "SE": "SWE", "TR": "TUR",
    "US": "USA",
}  # fmt: skip
# Reviewed by hand. The newest Turkish wage is of 2024, and prices there have changed too much since.
FAST_PRICES = ("TR",)
EMPLOYEES, EVERYONE = "ICSE93_1", "_T"


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def build(raw: Path, retrieved: date) -> dict[str, object]:
    wages: dict[str, dict[int, tuple[str, str]]] = {}
    for row in _rows(raw / "wage.csv"):
        # "V" is money of the year itself; the other rows are corrected for inflation.
        if row["PRICE_BASE"] == "V" and row["OBS_VALUE"]:
            years = wages.setdefault(row["REF_AREA"], {})
            years[int(row["TIME_PERIOD"])] = (row["UNIT_MEASURE"], row["OBS_VALUE"])
    hours: dict[tuple[str, str], dict[int, str]] = {}
    for row in _rows(raw / "hours.csv"):
        whole_group = row["AGE"] == "_T" and row["SEX"] == "_T"
        # The table holds a plain zero where a country reports nothing, as Canada does.
        if whole_group and row["WORK_TIME_ARNGMNT"] == "FT" and Decimal(row["OBS_VALUE"] or 0) > 0:
            years_of = hours.setdefault((row["REF_AREA"], row["WORKER_STATUS"]), {})
            years_of[int(row["TIME_PERIOD"])] = row["OBS_VALUE"]

    found, gaps = {}, {}
    for iso2, iso3 in COUNTRIES.items():
        # Japan and Korea publish the hours of everyone who works full time, not of employees alone.
        hours_of = EMPLOYEES if (iso3, EMPLOYEES) in hours else EVERYONE
        weekly = hours.get((iso3, hours_of), {})
        pay = wages.get(iso3, {})
        years = [year for year in sorted(pay) if year >= FIRST_YEAR and year in weekly]
        if iso2 in FAST_PRICES:
            gaps[iso2] = "fast"
        elif not years:
            gaps[iso2] = "no_hours"
        else:
            (currency,) = {pay[year][0] for year in years}
            found[iso2] = {
                "currency": currency,
                "hours_of": "employees" if hours_of == EMPLOYEES else "everyone",
                "years": {
                    str(year): [
                        str(Decimal(pay[year][1]).quantize(Decimal(1))),
                        str(Decimal(weekly[year]).quantize(Decimal("0.1"))),
                    ]
                    for year in years
                },
            }
    return {
        "schema": 1,
        "retrieved": retrieved.isoformat(),
        "licence": LICENCE,
        "files": {
            name: {"url": url, "sha256": hashlib.sha256((raw / name).read_bytes()).hexdigest()}
            for name, url in RAW_FILES.items()
        },
        "countries": found,
        "gaps": gaps,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--retrieved", type=date.fromisoformat, required=True)
    options = parser.parse_args()
    data = build(options.raw, options.retrieved)
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Pay for {len(data['countries'])} countries written to {OUTPUT}")  # type: ignore[arg-type]


if __name__ == "__main__":
    main()
