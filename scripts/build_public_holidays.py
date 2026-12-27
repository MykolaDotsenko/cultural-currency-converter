"""Build the public-holiday dataset that a fresh installation starts with.

The dates come from the open ``holidays`` package (MIT licence), which works them out from each
country's laws and official announcements. It is needed only here, so it is not a dependency of
the application. In a separate environment run::

    pip install holidays==0.111
    python scripts/build_public_holidays.py --years 2026 2027 --retrieved 2026-12-23

Run it again every autumn, when most countries have announced the next year, and review the diff.
The script changes names only: one spelling for the days of one holiday, so that they can be shown
as one stay-closed period, and a separate mark for tentative dates and days off in lieu.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from datetime import date, timedelta
from importlib.metadata import version
from pathlib import Path

import holidays

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "apps/culture/data/public_holidays.json"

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
    "US",
    "ZA",
]
# Where English is a local language its own names are used: Deepavali in Singapore, not Diwali.
LOCAL_ENGLISH = {
    "AU": "en_AU",
    "CA": "en_CA",
    "GB": "en_GB",
    "IN": "en_IN",
    "NZ": "en_NZ",
    "SG": "en_SG",
    "ZA": "en_ZA",
}

TENTATIVE = "tentative"
IN_LIEU = "in_lieu"
CUSTOMARY = "customary"

# Not public holidays by law, yet most shops and offices close or shut early on these days.
CUSTOMARY_DAYS = {
    "BR": ("optional", ("Carnival", "Ash Wednesday", "Corpus Christi")),
    "DK": ("optional", ("Constitution Day", "Christmas Eve", "New Year's Eve")),
    "PT": ("optional", ("Carnival",)),
    "SE": ("de_facto", ("Midsummer Eve", "Christmas Eve", "New Year's Eve")),
}

# Official names that hide a day every visitor knows.
KNOWN_AS = {
    "Universal Fraternization Day": "New Year's Day",
    "Independent Czech State Restoration Day": "New Year's Day",
}
# Observances that the law calls public holidays although nothing closes. In California people may
# take Diwali off, but offices stay open. In India the same day is a holiday for everyone.
OPEN_AS_USUAL = {"US": {"Susan B. Anthony Day", "Diwali"}}
# In Bavaria a town with a Catholic majority also rests on Assumption Day, and Munich is one.
REGION_CATEGORIES = {"DE-BY": ("public", "catholic")}

_NAMELESS = re.compile(r"^(Day off \(substituted from [^)]*\)|Substitute Holiday)$")
_ESTIMATED = re.compile(r"\s*\((?:[^)]*, )?estimated\)$")
_SUBSTITUTE = re.compile(
    r"\s*\((?:observed|in lieu|substitute[^)]*)\)$|^(?:Alternative holiday for|Monday following) ",
    re.IGNORECASE,
)
_PART_OF = (
    (re.compile(r"^The (?:day preceding|second day of) "), ""),
    (re.compile(r"^(Eid al-(?:Fitr|Adha)) (?:Second Day|Holiday)$"), r"\1"),
)


def _regions() -> dict[tuple[str, str], str]:
    path = ROOT / "apps/culture/holiday_regions.py"
    spec = importlib.util.spec_from_file_location("holiday_regions", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"Cannot read {path}.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CITY_HOLIDAY_REGIONS


def _plain(name: str) -> tuple[str, str]:
    """The name people know, and what is special about this day."""

    mark = ""
    if _ESTIMATED.search(name):
        name, mark = _ESTIMATED.sub("", name), TENTATIVE
    if _SUBSTITUTE.search(name):
        name, mark = _SUBSTITUTE.sub("", name), mark or IN_LIEU
    for pattern, replacement in _PART_OF:
        name = pattern.sub(replacement, name)
    name = " ".join(name.split())
    return KNOWN_AS.get(name, name), mark


def _calendar(code: str, years: list[int], region: str = "") -> dict[date, tuple[str, str]]:
    source = holidays.country_holidays(
        code,
        subdiv=region.partition("-")[2] or None,
        years=years,
        language=LOCAL_ENGLISH.get(code, "en_US"),
        categories=REGION_CATEGORIES.get(region),
    )
    days: dict[date, tuple[str, str]] = {}
    for day in sorted(source):
        if day.year not in years or source[day] in OPEN_AS_USUAL.get(code, ()):
            continue
        names = source[day].split("; ")
        if all(_NAMELESS.match(name) for name in names):
            # A nameless day off belongs to the holiday it is next to.
            # A weekend may lie between them.
            neighbour = next(
                (days[near] for back in (1, 2, 3) if (near := day - timedelta(days=back)) in days),
                None,
            )
            following = source.get(day + timedelta(days=1), "").split("; ")[0]
            if neighbour is None and not following:
                raise SystemExit(f"{code} {day}: a day off without a holiday next to it.")
            days[day] = (neighbour[0] if neighbour else _plain(following)[0], IN_LIEU)
            continue
        plain = [_plain(name) for name in names if not _NAMELESS.match(name)]
        days[day] = (
            ", ".join(dict.fromkeys(name for name, _ in plain)),
            next((mark for _, mark in plain if mark), ""),
        )
    return days


def _customary(code: str, years: list[int]) -> dict[date, tuple[str, str]]:
    if code not in CUSTOMARY_DAYS:
        return {}
    category, names = CUSTOMARY_DAYS[code]
    source = holidays.country_holidays(
        code, years=years, language=LOCAL_ENGLISH.get(code, "en_US"), categories=(category,)
    )
    found = {day: (source[day], CUSTOMARY) for day in source if source[day] in names}
    if {name for name, _ in found.values()} != set(names):
        raise SystemExit(f"{code}: the customary days have changed, review CUSTOMARY_DAYS.")
    return found


def build(years: list[int], retrieved: str) -> dict[str, object]:
    regions = _regions()
    countries: dict[str, list[list[object]]] = {}
    for code in COUNTRIES:
        national = _customary(code, years) | _calendar(code, years)
        rows: list[list[object]] = [
            [day.isoformat(), name, mark, []] for day, (name, mark) in national.items()
        ]
        # One row for a day that several regions share, so that a country page names it once.
        shared: dict[tuple[date, str, str], list[str]] = {}
        for region in sorted({r for (country, _), r in regions.items() if country == code}):
            for day, (name, mark) in _calendar(code, years, region).items():
                if day not in national:
                    shared.setdefault((day, name, mark), []).append(region)
        rows += [
            [day.isoformat(), name, mark, where] for (day, name, mark), where in shared.items()
        ]
        for year in years:
            count = sum(str(row[0]).startswith(str(year)) for row in rows)
            if not 4 <= count <= 40:
                raise SystemExit(f"{code} {year}: {count} holidays is not plausible.")
        countries[code] = sorted(rows, key=lambda row: (str(row[0]), str(row[1])))
    return {
        "source_name": "Open calendar of public holidays",
        "source_url": "https://github.com/vacanza/holidays",
        "source_version": f"holidays {version('holidays')}, MIT licence",
        "retrieved": retrieved,
        "years": years,
        "countries": countries,
    }


def _dump(data: dict[str, object]) -> str:
    """One line for each day keeps the yearly diff readable."""

    head = {key: value for key, value in data.items() if key != "countries"}
    countries = data["countries"]
    assert isinstance(countries, dict)
    blocks = [
        f'    "{code}": [\n'
        + ",\n".join(f"      {json.dumps(row, ensure_ascii=False)}" for row in rows)
        + "\n    ]"
        for code, rows in countries.items()
    ]
    text = json.dumps(head, ensure_ascii=False, indent=2)
    return text[:-2] + ',\n  "countries": {\n' + ",\n".join(blocks) + "\n  }\n}\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", type=int, nargs="+", required=True)
    parser.add_argument("--retrieved", required=True, help="The day of the review, YYYY-MM-DD.")
    options = parser.parse_args()
    date.fromisoformat(options.retrieved)
    data = build(sorted(options.years), options.retrieved)
    OUTPUT.write_text(_dump(data), encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
