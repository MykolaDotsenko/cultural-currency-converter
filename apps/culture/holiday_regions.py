"""The part of a country whose public holidays apply in each supported city.

Many countries leave some holidays to their states or regions: Easter Monday is a holiday in
London but not everywhere in the United Kingdom. Cities that are absent here only have the
holidays of the whole country.
"""

from __future__ import annotations

CITY_HOLIDAY_REGIONS: dict[tuple[str, str], str] = {
    ("AU", "sydney"): "AU-NSW",
    ("BR", "sao-paulo"): "BR-SP",
    ("CA", "toronto"): "CA-ON",
    ("CH", "zurich"): "CH-ZH",
    ("DE", "berlin"): "DE-BE",
    ("DE", "hamburg"): "DE-HH",
    ("DE", "munich"): "DE-BY",
    ("ES", "barcelona"): "ES-CT",
    ("ES", "madrid"): "ES-MD",
    ("ES", "seville"): "ES-AN",
    ("ES", "valencia"): "ES-VC",
    ("GB", "edinburgh"): "GB-SCT",
    ("GB", "london"): "GB-ENG",
    ("GB", "manchester"): "GB-ENG",
    ("IT", "milan"): "IT-MI",
    ("IT", "rome"): "IT-RM",
    ("IT", "venice"): "IT-VE",
    ("NZ", "auckland"): "NZ-AUK",
    ("PT", "lisbon"): "PT-11",
    ("US", "los-angeles"): "US-CA",
    ("US", "new-york"): "US-NY",
    ("US", "san-francisco"): "US-CA",
}


def holiday_region(country_code: str, city_slug: str) -> str:
    return CITY_HOLIDAY_REGIONS.get((country_code.upper(), city_slug), "")
