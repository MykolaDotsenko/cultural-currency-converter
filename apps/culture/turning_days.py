"""Five days that changed money: the checked figures behind the story page.

Every figure comes from the source named beside it. The page draws them in their true scale, so
the numbers live here, where a test can hold them against the drawing.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class TurningDay:
    slug: str
    year: int
    # The large photo, and a second picture beside the text.
    picture: str
    second_picture: str
    source_name: str
    source_url: str
    # Words of the source that carry the figure, in its own language.
    quote: str


TURNING_DAYS = (
    TurningDay(
        slug="mark",
        year=1923,
        picture="berlin-bank-1923",
        second_picture="wallpaper-money",
        source_name="Deutsche Bundesbank",
        source_url=(
            "https://www.bundesbank.de/en/tasks/topics/inflation-lessons-learnt-from-history-666006"
        ),
        quote=(
            "the sum of all German war debt, valued at 154 billion Mark, dropped to just 15.4 "
            "Pfennig on the day the Rentenmark was introduced"
        ),
    ),
    TurningDay(
        slug="crash",
        year=1929,
        picture="wall-street-1929",
        second_picture="bank-run-1931",
        source_name="Federal Reserve History",
        source_url="https://www.federalreservehistory.org/essays/stock-market-crash-of-1929",
        quote="the Dow closed at 41.22, its lowest value of the twentieth century",
    ),
    TurningDay(
        slug="pengo",
        year=1946,
        picture="sextillion-pengo",
        second_picture="",
        source_name="Magyar Nemzeti Bank",
        source_url=(
            "https://www.mnb.hu/letoltes/"
            "mnb-70-years-of-the-forint-road-from-hyperinflation-to-price-stability.pdf"
        ),
        quote=(
            "400,000 quadrillion ordinary pengős equalled 200 million tax pengős, which then "
            "became equivalent to 1 new forint"
        ),
    ),
    TurningDay(
        slug="penny",
        year=1971,
        picture="decimal-day",
        second_picture="",
        source_name="Royal Mint Museum",
        source_url="https://www.royalmintmuseum.org.uk/journal/history/decimalisation/",
        quote="a pound of 20 shillings or 240 pence",
    ),
    TurningDay(
        slug="euro",
        year=2002,
        picture="euro-starter-kit",
        second_picture="",
        source_name="European Central Bank",
        source_url="https://www.ecb.europa.eu/euro/intro/html/index.en.html",
        quote="1 ITL 1936.27",
    ),
)

# One dollar in marks. The first figure is "over 1000", in a letter of August 1922.
MARKS_FOR_A_DOLLAR_1922 = 1_000
MARKS_FOR_A_DOLLAR_1923 = 4_200_000_000_000
MARKS_SOURCE_URL = (
    "https://www.bundesbank.de/resource/blob/908074/b47509e0d6da7da6d4f79c55db380de3/mL/"
    "inflation-1923-flyer-data.pdf"
)

# The Dow Jones index: its peak on 3 September 1929 and its floor on 8 July 1932.
DOW_PEAK = Decimal("381.17")
DOW_FLOOR = Decimal("41.22")

# Hungary counts in the long scale, where a quadrillion has 24 zeros.
PENGO_FOR_A_FORINT = 400_000 * 10**24

SHILLINGS_IN_A_POUND = 20
PENCE_IN_A_SHILLING = 12
NEW_PENCE_IN_A_POUND = 100

# What one euro was worth in the twelve moneys that people stopped paying with in 2002.
EURO_RATES = (
    ("Italy", "ITL", Decimal("1936.27")),
    ("Greece", "GRD", Decimal("340.750")),
    ("Portugal", "PTE", Decimal("200.482")),
    ("Spain", "ESP", Decimal("166.386")),
    ("Belgium", "BEF", Decimal("40.3399")),
    ("Luxembourg", "LUF", Decimal("40.3399")),
    ("Austria", "ATS", Decimal("13.7603")),
    ("France", "FRF", Decimal("6.55957")),
    ("Finland", "FIM", Decimal("5.94573")),
    ("Netherlands", "NLG", Decimal("2.20371")),
    ("Germany", "DEM", Decimal("1.95583")),
    ("Ireland", "IEP", Decimal("0.787564")),
)


def kilometres_of_marks() -> int:
    """How long one dollar became, if the marks of August 1922 are one millimetre."""

    millimetres = MARKS_FOR_A_DOLLAR_1923 // MARKS_FOR_A_DOLLAR_1922
    return millimetres // 1_000_000


def left_of_a_hundred() -> int:
    """What stayed of 100 dollars in the shares of the index, from its peak to its floor."""

    return round(DOW_FLOOR / DOW_PEAK * 100)


def pengo_groups() -> tuple[str, ...]:
    """The price of one forint, three digits at a time."""

    return tuple(f"{PENGO_FOR_A_FORINT:,}".split(","))
