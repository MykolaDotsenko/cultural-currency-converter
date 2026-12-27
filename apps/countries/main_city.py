"""Which city speaks for a country that has several.

A country chosen without a city opens on this one, and the country guide takes its city prices from
here alone, so one list never mixes the coffee of one city with the lunch of another.
"""

from __future__ import annotations

# Only countries with more than one city need an entry.
MAIN_CITIES = {
    "DE": "berlin",
    "ES": "madrid",
    "FI": "helsinki",
    "FR": "paris",
    "GB": "london",
    "IT": "rome",
    "JP": "tokyo",
    "MX": "mexico-city",
    "NO": "oslo",
    "PL": "warsaw",
    "TH": "bangkok",
    "TR": "istanbul",
    "UA": "kyiv",
    "US": "new-york",
}


def main_city_slug(country_code: str) -> str:
    return MAIN_CITIES.get(country_code.strip().upper(), "")
