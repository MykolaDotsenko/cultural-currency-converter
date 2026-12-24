from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from apps.countries.models import City, Country, Currency
from apps.culture.models import (
    TypicalPrice,
    TypicalPriceCategory,
    TypicalPriceConfidence,
    TypicalPriceSourceClass,
)
from apps.culture.price_quality import TypicalPriceUnit

_WAVE_ONE_OBSERVED_AT = date(2026, 10, 1)
_WAVE_ONE_VERIFIED_AT = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
_WAVE_TWO_OBSERVED_AT = date(2026, 10, 1)
_WAVE_TWO_VERIFIED_AT = datetime(2026, 10, 1, 13, 0, tzinfo=UTC)
_CITY_CONTEXT_SOURCE_CLASS = TypicalPriceSourceClass.APPROXIMATE_CONTEXTUAL
_CITY_CONTEXT_CONFIDENCE = TypicalPriceConfidence.MEDIUM


@dataclass(frozen=True, slots=True)
class _PriceSpec:
    category: str
    unit: str
    label: str
    amount_low: Decimal
    amount_high: Decimal | None
    source_name: str
    source_url: str
    source_class: str
    confidence: str
    notes: str
    display_order: int


@dataclass(frozen=True, slots=True)
class _CitySpec:
    country_code: str
    currency_code: str
    slug: str
    name: str
    prices: tuple[_PriceSpec, ...]


def _money(value: str) -> Decimal:
    return Decimal(value)


def _context_price(
    *,
    category: str,
    unit: str,
    label: str,
    low: str,
    high: str | None,
    city_name: str,
    source_url: str,
    notes: str,
    display_order: int,
) -> _PriceSpec:
    return _PriceSpec(
        category=category,
        unit=unit,
        label=label,
        amount_low=_money(low),
        amount_high=_money(high) if high is not None else None,
        source_name=f"Numbeo · {city_name}",
        source_url=source_url,
        source_class=_CITY_CONTEXT_SOURCE_CLASS,
        confidence=_CITY_CONTEXT_CONFIDENCE,
        notes=notes,
        display_order=display_order,
    )


def _transit_price(
    *,
    label: str,
    low: str,
    high: str | None,
    source_name: str,
    source_url: str,
    notes: str,
) -> _PriceSpec:
    return _PriceSpec(
        category=TypicalPriceCategory.TRANSIT,
        unit=TypicalPriceUnit.RIDE,
        label=label,
        amount_low=_money(low),
        amount_high=_money(high) if high is not None else None,
        source_name=source_name,
        source_url=source_url,
        source_class=TypicalPriceSourceClass.AUTHORITATIVE,
        confidence=TypicalPriceConfidence.HIGH,
        notes=notes,
        display_order=30,
    )


def _context_transit(*, city_name: str, source_url: str, low: str, high: str | None) -> _PriceSpec:
    """A crowdsourced fare, for cities whose operator page could not be read directly."""

    return _context_price(
        category=TypicalPriceCategory.TRANSIT,
        unit=TypicalPriceUnit.RIDE,
        label="One-way public transport ticket",
        low=low,
        high=high,
        city_name=city_name,
        source_url=source_url,
        notes=(
            "City-level crowdsourced fare range reviewed on 2026-12-23; not an official tariff. "
            "Distance, time of day and ticket type can change the fare."
        ),
        display_order=30,
    )


def _city_prices(
    *,
    city_name: str,
    source_url: str,
    coffee: tuple[str, str],
    meal: tuple[str, str],
    groceries: tuple[str, str],
    transit: _PriceSpec | None,
    reviewed_on: str = "2026-10-01",
) -> tuple[_PriceSpec, ...]:
    reviewed_note = (
        f"City-level crowdsourced price range reviewed on {reviewed_on}; "
        "contextual rather than authoritative."
    )
    prices = [
        _context_price(
            category=TypicalPriceCategory.COFFEE,
            unit=TypicalPriceUnit.SERVING,
            label="Cappuccino",
            low=coffee[0],
            high=coffee[1],
            city_name=city_name,
            source_url=source_url,
            notes=reviewed_note,
            display_order=10,
        ),
        _context_price(
            category=TypicalPriceCategory.CASUAL_MEAL,
            unit=TypicalPriceUnit.MEAL,
            label="Inexpensive restaurant meal",
            low=meal[0],
            high=meal[1],
            city_name=city_name,
            source_url=source_url,
            notes=reviewed_note,
            display_order=20,
        ),
    ]
    if transit is not None:
        prices.append(transit)
    prices.append(
        _context_price(
            category=TypicalPriceCategory.GROCERIES,
            unit=TypicalPriceUnit.BASKET,
            label="Basic grocery basket",
            low=groceries[0],
            high=groceries[1],
            city_name=city_name,
            source_url=source_url,
            notes=(
                "Derived from the source's city-level ranges for a fixed basket: "
                "1 L milk + 500 g fresh white bread + 1 kg white rice + 12 eggs. "
                f"Reviewed on {reviewed_on}; contextual rather than authoritative."
            ),
            display_order=40,
        )
    )
    return tuple(prices)


_HELSINKI_SOURCE = "https://de.numbeo.com/lebenshaltungskosten/stadt/Helsinki"
_TURKU_SOURCE = "https://de.numbeo.com/lebenshaltungskosten/stadt/Turku"
_STOCKHOLM_SOURCE = "https://de.numbeo.com/lebenshaltungskosten/stadt/Stockholm"
_COPENHAGEN_SOURCE = "https://de.numbeo.com/lebenshaltungskosten/stadt/Kopenhagen"
_OSLO_SOURCE = "https://de.numbeo.com/lebenshaltungskosten/stadt/Oslo"
_BERLIN_SOURCE = "https://de.numbeo.com/lebenshaltungskosten/stadt/Berlin"

_WAVE_ONE_CITIES: tuple[_CitySpec, ...] = (
    _CitySpec(
        country_code="FI",
        currency_code="EUR",
        slug="helsinki",
        name="Helsinki",
        prices=_city_prices(
            city_name="Helsinki",
            source_url=_HELSINKI_SOURCE,
            coffee=("3.00", "5.70"),
            meal=("13.70", "25.00"),
            groceries=("5.29", "14.30"),
            transit=_transit_price(
                label="HSL adult AB single ticket",
                low="3.30",
                high="3.50",
                source_name="HSL",
                source_url=(
                    "https://www.hsl.fi/en/tickets-and-fares/single-tickets/"
                    "single-ticket-prices-in-the-hsl-area"
                ),
                notes=(
                    "Adult AB single-ticket price observed 2026-10-01: €3.30 in the HSL app, "
                    "card or ticket machine and €3.50 with contactless payment."
                ),
            ),
        ),
    ),
    _CitySpec(
        country_code="FI",
        currency_code="EUR",
        slug="turku",
        name="Turku",
        prices=_city_prices(
            city_name="Turku",
            source_url=_TURKU_SOURCE,
            coffee=("3.00", "5.00"),
            meal=("13.00", "25.00"),
            groceries=("7.37", "10.88"),
            transit=_transit_price(
                label="Föli adult single ticket",
                low="3.15",
                high=None,
                source_name="Föli",
                source_url="https://www.foli.fi/en/tickets",
                notes=(
                    "Standard adult single-ticket price observed 2026-10-01. "
                    "Cash purchase has a separate higher fare and is intentionally not blended "
                    "into this anchor."
                ),
            ),
        ),
    ),
    _CitySpec(
        country_code="SE",
        currency_code="SEK",
        slug="stockholm",
        name="Stockholm",
        prices=_city_prices(
            city_name="Stockholm",
            source_url=_STOCKHOLM_SOURCE,
            coffee=("39.00", "75.00"),
            meal=("129.00", "283.30"),
            groceries=("93.00", "205.00"),
            transit=_transit_price(
                label="SL adult single journey ticket",
                low="43.00",
                high=None,
                source_name="SL",
                source_url=(
                    "https://sl.se/en/fares-and-tickets/visitor-tickets/single-journey-tickets"
                ),
                notes="Adult 75-minute single-journey ticket price observed 2026-10-01.",
            ),
        ),
    ),
    _CitySpec(
        country_code="DK",
        currency_code="DKK",
        slug="copenhagen",
        name="Copenhagen",
        prices=_city_prices(
            city_name="Copenhagen",
            source_url=_COPENHAGEN_SOURCE,
            coffee=("30.00", "60.00"),
            meal=("90.00", "300.00"),
            groceries=("55.00", "134.34"),
            transit=_transit_price(
                label="DOT adult 2-zone single ticket",
                low="24.00",
                high=None,
                source_name="Public Transport Denmark (DOT)",
                source_url="https://www.publictransport.dk/en/tickets",
                notes=(
                    "Adult single tickets start at DKK 24 for 2 zones; "
                    "official fare page reviewed 2026-10-01."
                ),
            ),
        ),
    ),
    _CitySpec(
        country_code="NO",
        currency_code="NOK",
        slug="oslo",
        name="Oslo",
        prices=_city_prices(
            city_name="Oslo",
            source_url=_OSLO_SOURCE,
            coffee=("38.17", "80.00"),
            meal=("148.92", "300.00"),
            groceries=("96.40", "218.00"),
            transit=_transit_price(
                label="Ruter adult Zone 1 single ticket",
                low="46.00",
                high=None,
                source_name="Ruter",
                source_url=(
                    "https://ruter.no/en/about-our-tickets/ticket-prices/how-prices-are-set"
                ),
                notes=(
                    "Adult Zone 1 single-ticket fare effective from 2026-01-25 and "
                    "reviewed 2026-10-01."
                ),
            ),
        ),
    ),
    _CitySpec(
        country_code="DE",
        currency_code="EUR",
        slug="berlin",
        name="Berlin",
        prices=_city_prices(
            city_name="Berlin",
            source_url=_BERLIN_SOURCE,
            coffee=("2.50", "5.00"),
            meal=("10.00", "30.00"),
            groceries=("5.94", "15.12"),
            transit=_transit_price(
                label="BVG adult AB single ticket",
                low="4.00",
                high=None,
                source_name="BVG",
                source_url=(
                    "https://www.bvg.de/en/subscriptions-and-tickets/all-tickets/"
                    "single-tickets/single-ticket"
                ),
                notes="Adult Berlin AB single-ticket fare observed 2026-10-01.",
            ),
        ),
    ),
)


_TOKYO_SOURCE = "https://www.numbeo.com/cost-of-living/in/Tokyo"
_SINGAPORE_SOURCE = "https://www.numbeo.com/cost-of-living/in/Singapore"
_TORONTO_SOURCE = "https://www.numbeo.com/cost-of-living/in/Toronto"
_AUCKLAND_SOURCE = "https://www.numbeo.com/cost-of-living/in/Auckland"

_WAVE_TWO_CITIES: tuple[_CitySpec, ...] = (
    _CitySpec(
        country_code="JP",
        currency_code="JPY",
        slug="tokyo",
        name="Tokyo",
        prices=_city_prices(
            city_name="Tokyo",
            source_url=_TOKYO_SOURCE,
            coffee=("261.24", "900.00"),
            meal=("800.00", "2000.00"),
            groceries=("1280.00", "2248.00"),
            transit=None,
        ),
    ),
    _CitySpec(
        country_code="SG",
        currency_code="SGD",
        slug="singapore",
        name="Singapore",
        prices=_city_prices(
            city_name="Singapore",
            source_url=_SINGAPORE_SOURCE,
            coffee=("4.23", "8.00"),
            meal=("7.00", "25.00"),
            groceries=("8.46", "24.00"),
            transit=_transit_price(
                label="Adult MRT/LRT card fare",
                low="1.28",
                high="2.57",
                source_name="Public Transport Council Singapore",
                source_url=("https://www.ptc.gov.sg/fares/public-transport-fares-and-passes/"),
                notes=(
                    "Adult card fare range across the published distance bands for MRT/LRT; "
                    "official fare table reviewed 2026-10-01."
                ),
            ),
        ),
    ),
    _CitySpec(
        country_code="CA",
        currency_code="CAD",
        slug="toronto",
        name="Toronto",
        prices=_city_prices(
            city_name="Toronto",
            source_url=_TORONTO_SOURCE,
            coffee=("3.00", "8.00"),
            meal=("16.00", "39.00"),
            groceries=("9.57", "25.99"),
            transit=_transit_price(
                label="TTC adult single fare",
                low="3.30",
                high="3.35",
                source_name="Toronto Transit Commission (TTC)",
                source_url="https://www.ttc.ca/Fares-and-passes",
                notes=(
                    "Adult fare reviewed 2026-10-01: CAD 3.30 with PRESTO/contactless and "
                    "CAD 3.35 with cash or one-ride PRESTO ticket."
                ),
            ),
        ),
    ),
    _CitySpec(
        country_code="NZ",
        currency_code="NZD",
        slug="auckland",
        name="Auckland",
        prices=_city_prices(
            city_name="Auckland",
            source_url=_AUCKLAND_SOURCE,
            coffee=("5.08", "8.00"),
            meal=("20.00", "40.00"),
            groceries=("13.94", "26.20"),
            transit=_transit_price(
                label="Auckland adult 1-zone bus/train fare",
                low="3.00",
                high=None,
                source_name="Auckland Transport",
                source_url=(
                    "https://at.govt.nz/bus-train-ferry/fares-and-discounts/"
                    "public-transport-fare-changes"
                ),
                notes=(
                    "Adult AT HOP/contactless 1-zone bus/train fare effective 2026-02-01 and "
                    "reviewed 2026-10-01."
                ),
            ),
        ),
    ),
)


# Wave three intentionally includes **only** transport tariffs supported by
# contemporaneous official operator/municipal evidence. No invented costs of
# living or "average city" prices are included for unsupported categories.
_WAVE_THREE_OBSERVED_AT = date(2026, 10, 10)
_WAVE_THREE_VERIFIED_AT = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)

_WAVE_THREE_CITIES: tuple[_CitySpec, ...] = (
    _CitySpec(
        country_code="CH",
        currency_code="CHF",
        slug="zurich",
        name="Zurich",
        prices=(
            _transit_price(
                label="ZVV adult 2nd-class 1–2-zone single ticket",
                low="4.70",
                high=None,
                source_name="Zürcher Verkehrsverbund (ZVV)",
                source_url=(
                    "https://www.zvv.ch/en/travelcards-and-tickets/tickets/single-tickets.html"
                ),
                notes=(
                    "Official ZVV adult second-class 1–2-zone, one-hour single ticket; "
                    "Zurich zone 110 counts as two zones. Reviewed 2026-10-10. "
                    "Other zones, classes and discounts differ."
                ),
            ),
        ),
    ),
    _CitySpec(
        country_code="PL",
        currency_code="PLN",
        slug="warsaw",
        name="Warsaw",
        prices=(
            _transit_price(
                label="Warsaw adult 75-minute Zone 1 ticket",
                low="4.40",
                high=None,
                source_name="City of Warsaw — Warszawa 19115",
                source_url=(
                    "https://warszawa19115.pl/-/bilety-kr%C3%B3tkookresowe-w-komunikacji-miejskiej"
                ),
                notes=(
                    "Standard adult 75-minute ticket for Zone 1, not Zones 1+2; "
                    "source tariff updated 2025-11-20 and checked 2026-10-10. "
                    "Discounted and longer-distance tickets differ."
                ),
            ),
        ),
    ),
)

_WAVE_FOUR_OBSERVED_AT = date(2026, 12, 22)
_WAVE_FOUR_VERIFIED_AT = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

_WAVE_FOUR_CITIES: tuple[_CitySpec, ...] = (
    _CitySpec(
        country_code="FR",
        currency_code="EUR",
        slug="paris",
        name="Paris",
        prices=_city_prices(
            city_name="Paris",
            source_url="https://www.numbeo.com/cost-of-living/in/Paris",
            coffee=("3.00", "6.00"),
            meal=("12.00", "25.00"),
            groceries=("6.07", "13.55"),
            reviewed_on="2026-12-22",
            transit=_transit_price(
                label="Metro-Train-RER single ticket",
                low="2.55",
                high="2.60",
                source_name="RATP",
                source_url="https://www.ratp.fr/en/titres-et-tarifs/ticket-metro-train-rer",
                notes=(
                    "Full-fare single ticket reviewed 2026-12-22: €2.55 through 31 December 2026 "
                    "and €2.60 from 1 January 2027. Airport journeys and reduced fares differ."
                ),
            ),
        ),
    ),
)


_WAVE_FIVE_OBSERVED_AT = date(2026, 12, 23)
_WAVE_FIVE_VERIFIED_AT = datetime(2026, 12, 23, 0, 30, tzinfo=UTC)

# Read from the source pages themselves. They list bread and rice per pound, so the fixed basket
# scales those two to 500 g and 1 kg. Zurich and Warsaw keep their official wave-three fares.
_WAVE_FIVE_CITIES: tuple[_CitySpec, ...] = (
    _CitySpec(
        country_code="US",
        currency_code="USD",
        slug="new-york",
        name="New York",
        prices=_city_prices(
            city_name="New York",
            source_url="https://www.numbeo.com/cost-of-living/in/New-York",
            coffee=("5.00", "12.00"),
            meal=("20.00", "50.00"),
            groceries=("6.60", "29.95"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="New York",
                source_url="https://www.numbeo.com/cost-of-living/in/New-York",
                low="3.00",
                high=None,
            ),
        ),
    ),
    _CitySpec(
        country_code="GB",
        currency_code="GBP",
        slug="london",
        name="London",
        prices=_city_prices(
            city_name="London",
            source_url="https://www.numbeo.com/cost-of-living/in/London",
            coffee=("3.25", "5.00"),
            meal=("12.50", "35.00"),
            groceries=("5.19", "14.00"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="London",
                source_url="https://www.numbeo.com/cost-of-living/in/London",
                low="2.50",
                high="4.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="AU",
        currency_code="AUD",
        slug="sydney",
        name="Sydney",
        prices=_city_prices(
            city_name="Sydney",
            source_url="https://www.numbeo.com/cost-of-living/in/Sydney",
            coffee=("4.50", "8.00"),
            meal=("20.00", "40.00"),
            groceries=("10.43", "25.80"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Sydney",
                source_url="https://www.numbeo.com/cost-of-living/in/Sydney",
                low="3.30",
                high="10.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="CH",
        currency_code="CHF",
        slug="zurich",
        name="Zurich",
        prices=_city_prices(
            city_name="Zurich",
            source_url="https://www.numbeo.com/cost-of-living/in/Zurich",
            coffee=("3.00", "7.00"),
            meal=("20.00", "50.00"),
            groceries=("8.66", "19.98"),
            reviewed_on="2026-12-23",
            transit=None,
        ),
    ),
    _CitySpec(
        country_code="PL",
        currency_code="PLN",
        slug="warsaw",
        name="Warsaw",
        prices=_city_prices(
            city_name="Warsaw",
            source_url="https://www.numbeo.com/cost-of-living/in/Warsaw",
            coffee=("6.00", "22.00"),
            meal=("34.00", "60.00"),
            groceries=("20.91", "48.91"),
            reviewed_on="2026-12-23",
            transit=None,
        ),
    ),
)


_WAVE_SIX_OBSERVED_AT = date(2026, 12, 23)
_WAVE_SIX_VERIFIED_AT = datetime(2026, 12, 23, 9, 45, tzinfo=UTC)

# The first city of each country that joined with the thirty-country release, read and scaled the
# same way as wave five.
_WAVE_SIX_CITIES: tuple[_CitySpec, ...] = (
    _CitySpec(
        country_code="IT",
        currency_code="EUR",
        slug="rome",
        name="Rome",
        prices=_city_prices(
            city_name="Rome",
            source_url="https://www.numbeo.com/cost-of-living/in/Rome",
            coffee=("1.20", "2.50"),
            meal=("12.00", "25.00"),
            groceries=("7.04", "14.50"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Rome",
                source_url="https://www.numbeo.com/cost-of-living/in/Rome",
                low="1.50",
                high="2.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="ES",
        currency_code="EUR",
        slug="madrid",
        name="Madrid",
        prices=_city_prices(
            city_name="Madrid",
            source_url="https://www.numbeo.com/cost-of-living/in/Madrid",
            coffee=("1.80", "4.00"),
            meal=("12.00", "25.00"),
            groceries=("5.64", "11.60"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Madrid",
                source_url="https://www.numbeo.com/cost-of-living/in/Madrid",
                low="1.10",
                high="2.50",
            ),
        ),
    ),
    _CitySpec(
        country_code="PT",
        currency_code="EUR",
        slug="lisbon",
        name="Lisbon",
        prices=_city_prices(
            city_name="Lisbon",
            source_url="https://www.numbeo.com/cost-of-living/in/Lisbon",
            coffee=("1.20", "4.00"),
            meal=("12.00", "20.00"),
            groceries=("5.50", "9.31"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Lisbon",
                source_url="https://www.numbeo.com/cost-of-living/in/Lisbon",
                low="1.80",
                high="3.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="NL",
        currency_code="EUR",
        slug="amsterdam",
        name="Amsterdam",
        prices=_city_prices(
            city_name="Amsterdam",
            source_url="https://www.numbeo.com/cost-of-living/in/Amsterdam",
            coffee=("3.00", "6.00"),
            meal=("15.00", "30.00"),
            groceries=("6.48", "14.46"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Amsterdam",
                source_url="https://www.numbeo.com/cost-of-living/in/Amsterdam",
                low="3.00",
                high="3.90",
            ),
        ),
    ),
    _CitySpec(
        country_code="CZ",
        currency_code="CZK",
        slug="prague",
        name="Prague",
        prices=_city_prices(
            city_name="Prague",
            source_url="https://www.numbeo.com/cost-of-living/in/Prague",
            coffee=("50.00", "91.40"),
            meal=("170.00", "398.13"),
            groceries=("119.07", "298.80"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Prague",
                source_url="https://www.numbeo.com/cost-of-living/in/Prague",
                low="36.00",
                high="46.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="TR",
        currency_code="TRY",
        slug="istanbul",
        name="Istanbul",
        prices=_city_prices(
            city_name="Istanbul",
            source_url="https://www.numbeo.com/cost-of-living/in/Istanbul",
            coffee=("140.00", "350.00"),
            meal=("400.00", "1000.00"),
            groceries=("202.73", "532.14"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Istanbul",
                source_url="https://www.numbeo.com/cost-of-living/in/Istanbul",
                low="42.00",
                high="54.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="KR",
        currency_code="KRW",
        slug="seoul",
        name="Seoul",
        prices=_city_prices(
            city_name="Seoul",
            source_url="https://www.numbeo.com/cost-of-living/in/Seoul",
            coffee=("3000", "7000"),
            meal=("9000", "15000"),
            groceries=("11360", "25690"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Seoul",
                source_url="https://www.numbeo.com/cost-of-living/in/Seoul",
                low="1550",
                high="1600",
            ),
        ),
    ),
    _CitySpec(
        country_code="TH",
        currency_code="THB",
        slug="bangkok",
        name="Bangkok",
        prices=_city_prices(
            city_name="Bangkok",
            source_url="https://www.numbeo.com/cost-of-living/in/Bangkok",
            coffee=("50.00", "150.00"),
            meal=("60.00", "250.00"),
            groceries=("157.21", "336.01"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Bangkok",
                source_url="https://www.numbeo.com/cost-of-living/in/Bangkok",
                low="25.00",
                high="61.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="AE",
        currency_code="AED",
        slug="dubai",
        name="Dubai",
        prices=_city_prices(
            city_name="Dubai",
            source_url="https://www.numbeo.com/cost-of-living/in/Dubai",
            coffee=("12.00", "40.00"),
            meal=("25.00", "100.00"),
            groceries=("20.58", "55.80"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Dubai",
                source_url="https://www.numbeo.com/cost-of-living/in/Dubai",
                low="3.00",
                high="10.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="CN",
        currency_code="CNY",
        slug="shanghai",
        name="Shanghai",
        prices=_city_prices(
            city_name="Shanghai",
            source_url="https://www.numbeo.com/cost-of-living/in/Shanghai",
            coffee=("10.00", "39.00"),
            meal=("25.00", "50.00"),
            groceries=("28.70", "84.79"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Shanghai",
                source_url="https://www.numbeo.com/cost-of-living/in/Shanghai",
                low="2.00",
                high="5.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="IN",
        currency_code="INR",
        slug="delhi",
        name="Delhi",
        prices=_city_prices(
            city_name="Delhi",
            source_url="https://www.numbeo.com/cost-of-living/in/Delhi",
            coffee=("98.00", "400.00"),
            meal=("200.00", "800.00"),
            groceries=("231.50", "449.90"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Delhi",
                source_url="https://www.numbeo.com/cost-of-living/in/Delhi",
                low="20.00",
                high="70.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="ID",
        currency_code="IDR",
        slug="jakarta",
        name="Jakarta",
        prices=_city_prices(
            city_name="Jakarta",
            source_url="https://www.numbeo.com/cost-of-living/in/Jakarta",
            coffee=("16000", "54000"),
            meal=("30000", "75000"),
            groceries=("66980", "120920"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Jakarta",
                source_url="https://www.numbeo.com/cost-of-living/in/Jakarta",
                low="3500",
                high="7070",
            ),
        ),
    ),
    _CitySpec(
        country_code="MX",
        currency_code="MXN",
        slug="mexico-city",
        name="Mexico City",
        prices=_city_prices(
            city_name="Mexico City",
            source_url="https://www.numbeo.com/cost-of-living/in/Mexico-City",
            coffee=("35.00", "90.00"),
            meal=("100.00", "365.00"),
            groceries=("106.19", "227.99"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Mexico City",
                source_url="https://www.numbeo.com/cost-of-living/in/Mexico-City",
                low="5.00",
                high="10.00",
            ),
        ),
    ),
    _CitySpec(
        country_code="BR",
        currency_code="BRL",
        slug="sao-paulo",
        name="São Paulo",
        prices=_city_prices(
            city_name="São Paulo",
            source_url="https://www.numbeo.com/cost-of-living/in/Sao-Paulo",
            coffee=("8.00", "20.00"),
            meal=("30.00", "70.00"),
            groceries=("22.09", "54.78"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="São Paulo",
                source_url="https://www.numbeo.com/cost-of-living/in/Sao-Paulo",
                low="5.00",
                high="5.60",
            ),
        ),
    ),
    _CitySpec(
        country_code="ZA",
        currency_code="ZAR",
        slug="cape-town",
        name="Cape Town",
        prices=_city_prices(
            city_name="Cape Town",
            source_url="https://www.numbeo.com/cost-of-living/in/Cape-Town",
            coffee=("29.90", "50.00"),
            meal=("120.00", "400.00"),
            groceries=("74.49", "186.99"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Cape Town",
                source_url="https://www.numbeo.com/cost-of-living/in/Cape-Town",
                low="11.50",
                high="40.00",
            ),
        ),
    ),
)


_WAVE_SEVEN_OBSERVED_AT = date(2026, 12, 23)
_WAVE_SEVEN_VERIFIED_AT = datetime(2026, 12, 23, 23, 0, tzinfo=UTC)

# Read and scaled the same way as wave six. The page counted 173 contributors in twelve months.
_WAVE_SEVEN_CITIES: tuple[_CitySpec, ...] = (
    _CitySpec(
        country_code="UA",
        currency_code="UAH",
        slug="kyiv",
        name="Kyiv",
        prices=_city_prices(
            city_name="Kyiv",
            source_url="https://www.numbeo.com/cost-of-living/in/Kiev",
            coffee=("55.00", "120.00"),
            meal=("300.00", "600.00"),
            groceries=("177.00", "350.33"),
            reviewed_on="2026-12-23",
            transit=_context_transit(
                city_name="Kyiv",
                source_url="https://www.numbeo.com/cost-of-living/in/Kiev",
                low="30.00",
                high=None,
            ),
        ),
    ),
)


def _seed_curated_city_prices(
    *,
    cities: tuple[_CitySpec, ...],
    observed_at: date,
    verified_at: datetime,
) -> tuple[int, int]:
    created = existing = 0

    for city_spec in cities:
        country = Country.objects.get(iso2=city_spec.country_code)
        currency = Currency.objects.get(code=city_spec.currency_code)
        city, _city_created = City.objects.update_or_create(
            country=country,
            slug=city_spec.slug,
            defaults={"name": city_spec.name, "is_active": True},
        )

        for price_spec in city_spec.prices:
            row = TypicalPrice.objects.filter(
                country=country,
                city_ref=city,
                category=price_spec.category,
                unit=price_spec.unit,
                label=price_spec.label,
                observed_at=observed_at,
            ).first()
            row_created = row is None
            if row is None:
                row = TypicalPrice(
                    country=country,
                    city_ref=city,
                    category=price_spec.category,
                    unit=price_spec.unit,
                    label=price_spec.label,
                    observed_at=observed_at,
                )

            row.amount_low = price_spec.amount_low
            row.amount_high = price_spec.amount_high
            row.currency = currency
            row.source_name = price_spec.source_name
            row.source_url = price_spec.source_url
            row.verified_at = verified_at
            row.source_class = price_spec.source_class
            row.confidence = price_spec.confidence
            row.notes = price_spec.notes
            row.display_order = price_spec.display_order
            row.is_published = True
            row.full_clean()
            row.save()

            if row_created:
                created += 1
            else:
                existing += 1

    return created, existing


def seed_curated_city_prices_wave1() -> tuple[int, int]:
    """Seed reviewed European/Nordic city anchors through the canonical quality contract."""

    return _seed_curated_city_prices(
        cities=_WAVE_ONE_CITIES,
        observed_at=_WAVE_ONE_OBSERVED_AT,
        verified_at=_WAVE_ONE_VERIFIED_AT,
    )


def seed_curated_city_prices_wave2() -> tuple[int, int]:
    """Seed reviewed Asia/Oceania/North America city anchors without parallel state."""

    return _seed_curated_city_prices(
        cities=_WAVE_TWO_CITIES,
        observed_at=_WAVE_TWO_OBSERVED_AT,
        verified_at=_WAVE_TWO_VERIFIED_AT,
    )


def seed_curated_city_prices_wave3() -> tuple[int, int]:
    """Seed only reviewed official transit anchors for two additional cities."""

    return _seed_curated_city_prices(
        cities=_WAVE_THREE_CITIES,
        observed_at=_WAVE_THREE_OBSERVED_AT,
        verified_at=_WAVE_THREE_VERIFIED_AT,
    )


def seed_curated_city_prices_wave4() -> tuple[int, int]:
    """Seed the reviewed Paris anchors that accompany the France reference data."""

    return _seed_curated_city_prices(
        cities=_WAVE_FOUR_CITIES,
        observed_at=_WAVE_FOUR_OBSERVED_AT,
        verified_at=_WAVE_FOUR_VERIFIED_AT,
    )


def seed_curated_city_prices_wave5() -> tuple[int, int]:
    """Seed everyday anchors for five countries that had few or no reviewed prices."""

    return _seed_curated_city_prices(
        cities=_WAVE_FIVE_CITIES,
        observed_at=_WAVE_FIVE_OBSERVED_AT,
        verified_at=_WAVE_FIVE_VERIFIED_AT,
    )


def seed_curated_city_prices_wave6() -> tuple[int, int]:
    """Seed everyday anchors for the fifteen countries added in the thirty-country release."""

    return _seed_curated_city_prices(
        cities=_WAVE_SIX_CITIES,
        observed_at=_WAVE_SIX_OBSERVED_AT,
        verified_at=_WAVE_SIX_VERIFIED_AT,
    )


def seed_curated_city_prices_wave7() -> tuple[int, int]:
    """Seed everyday anchors for Kyiv, added together with Ukraine and the hryvnia."""

    return _seed_curated_city_prices(
        cities=_WAVE_SEVEN_CITIES,
        observed_at=_WAVE_SEVEN_OBSERVED_AT,
        verified_at=_WAVE_SEVEN_VERIFIED_AT,
    )
