"""Where the cities with reviewed prices lie, for one purpose: how far apart two of them are.

City centres in degrees, rounded to a hundredth (about a kilometre). A city that is missing here
is never called near.
"""

from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

_EARTH_RADIUS_KM = 6371.0

_CITY_CENTRES: dict[str, tuple[float, float]] = {
    "AE:dubai": (25.20, 55.27),
    "AU:sydney": (-33.87, 151.21),
    "BR:sao-paulo": (-23.55, -46.63),
    "CA:toronto": (43.65, -79.38),
    "CH:zurich": (47.37, 8.54),
    "CN:shanghai": (31.23, 121.47),
    "CZ:prague": (50.08, 14.44),
    "DE:berlin": (52.52, 13.40),
    "DK:copenhagen": (55.68, 12.57),
    "ES:barcelona": (41.39, 2.17),
    "ES:madrid": (40.42, -3.70),
    "ES:valencia": (39.47, -0.38),
    "FI:helsinki": (60.17, 24.94),
    "FI:turku": (60.45, 22.27),
    "FR:lyon": (45.76, 4.84),
    "FR:nice": (43.70, 7.27),
    "FR:paris": (48.86, 2.35),
    "GB:london": (51.51, -0.13),
    "ID:jakarta": (-6.21, 106.85),
    "IN:delhi": (28.61, 77.21),
    "IT:milan": (45.46, 9.19),
    "IT:rome": (41.90, 12.50),
    "IT:venice": (45.44, 12.33),
    "JP:fukuoka": (33.59, 130.40),
    "JP:hiroshima": (34.39, 132.46),
    "JP:kyoto": (35.01, 135.77),
    "JP:osaka": (34.69, 135.50),
    "JP:sapporo": (43.06, 141.35),
    "JP:tokyo": (35.68, 139.69),
    "KR:seoul": (37.57, 126.98),
    "MX:mexico-city": (19.43, -99.13),
    "NL:amsterdam": (52.37, 4.90),
    "NO:oslo": (59.91, 10.75),
    "NZ:auckland": (-36.85, 174.76),
    "PL:gdansk": (54.35, 18.65),
    "PL:krakow": (50.06, 19.94),
    "PL:warsaw": (52.23, 21.01),
    "PT:lisbon": (38.72, -9.14),
    "SE:stockholm": (59.33, 18.07),
    "SG:singapore": (1.35, 103.82),
    "TH:bangkok": (13.76, 100.50),
    "TR:istanbul": (41.01, 28.98),
    "UA:kyiv": (50.45, 30.52),
    "UA:lviv": (49.84, 24.03),
    "UA:odesa": (46.48, 30.73),
    "US:new-york": (40.71, -74.01),
    "ZA:cape-town": (-33.92, 18.42),
}


def distance_km(first: str, second: str) -> int | None:
    """The straight line between two cities, or None while one of them has no position."""

    if first not in _CITY_CENTRES or second not in _CITY_CENTRES:
        return None
    (lat_a, lon_a), (lat_b, lon_b) = (
        tuple(radians(degrees) for degrees in _CITY_CENTRES[token]) for token in (first, second)
    )
    half = sin((lat_b - lat_a) / 2) ** 2 + cos(lat_a) * cos(lat_b) * sin((lon_b - lon_a) / 2) ** 2
    return round(2 * _EARTH_RADIUS_KM * asin(sqrt(half)))
