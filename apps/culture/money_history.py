"""Reviewed yearly money history: consumer prices, exchange rates and one everyday price.

The numbers live in ``data/money_history.json``, built from open files by
``scripts/build_money_history.py``. Nothing here calls a provider, the database or AI. ADR-024
explains the method and its limits.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from apps.common.country_text import country_in_sentence

DATA_PATH = Path(__file__).resolve().parent / "data" / "money_history.json"

_EURO_RATES_SOURCE = "https://www.ecb.europa.eu/press/pr/date/1998/html/pr981231_2.en.html"
_EURO_RATES_LABEL = "European Central Bank"


@dataclass(frozen=True, slots=True)
class CurrencyEra:
    """The money people held at the end of each year in one country."""

    code: str
    name: str
    plural: str
    template: str
    first_year: int
    last_year: int | None
    # How many of these units equal one unit of the country's money today.
    units_per_current: Decimal = Decimal(1)
    minor_units: int = 2
    # A round, everyday sum for a sample trip.
    sample_amount: int = 10
    note: str = ""
    source_label: str = ""
    source_url: str = ""
    shillings: bool = False

    def covers(self, year: int) -> bool:
        return self.first_year <= year and (self.last_year is None or year <= self.last_year)


@dataclass(frozen=True, slots=True)
class MoneyCountry:
    iso2: str
    name: str
    eras: tuple[CurrencyEra, ...]
    # Years before this one are shown with ``caution``.
    caution_before: int = 0
    caution: str = ""

    def era(self, year: int) -> CurrencyEra:
        for era in self.eras:
            if era.covers(year):
                return era
        raise ValueError(f"{self.iso2} has no currency era for {year}")

    @property
    def place(self) -> str:
        """The name as it reads inside a sentence."""

        return country_in_sentence(self.name)

    @property
    def current_era(self) -> CurrencyEra:
        return self.eras[-1]


@dataclass(frozen=True, slots=True)
class BurgerPrice:
    observed_on: str
    price: Decimal
    euro_area_average: bool


def _euro() -> CurrencyEra:
    return CurrencyEra("EUR", "euro", "euros", "€{}", 2002, None)


_COUNTRIES = (
    MoneyCountry(
        "FI",
        "Finland",
        (
            CurrencyEra(
                "FIM (old)",
                "old markka",
                "old markkaa",
                "{} old markkaa",
                1960,
                1962,
                units_per_current=Decimal("594.573"),
                minor_units=0,
                sample_amount=1000,
                note=(
                    "On 1 January 1963 Finland took two zeros off its money: 100 old markkaa "
                    "became 1 new markka."
                ),
                source_label="Bank of Finland",
                source_url=(
                    "https://suomenpankki.fi/en/money-and-payments/the-markka2/"
                    "historical-finnish-banknotes-and-coins"
                ),
            ),
            CurrencyEra(
                "FIM",
                "markka",
                "markkaa",
                "{} markkaa",
                1963,
                2001,
                units_per_current=Decimal("5.94573"),
                sample_amount=100,
                note="Euro cash replaced the markka in 2002 at a fixed 5.94573 markkaa per euro.",
                source_label=_EURO_RATES_LABEL,
                source_url=_EURO_RATES_SOURCE,
            ),
            _euro(),
        ),
    ),
    MoneyCountry(
        "JP",
        "Japan",
        (CurrencyEra("JPY", "yen", "yen", "¥{}", 1960, None, minor_units=0, sample_amount=1000),),
    ),
    MoneyCountry(
        "FR",
        "France",
        (
            CurrencyEra(
                "FRF",
                "franc",
                "francs",
                "{} francs",
                1960,
                2001,
                units_per_current=Decimal("6.55957"),
                sample_amount=100,
                note="Euro cash replaced the franc in 2002 at a fixed 6.55957 francs per euro.",
                source_label=_EURO_RATES_LABEL,
                source_url=_EURO_RATES_SOURCE,
            ),
            _euro(),
        ),
    ),
    MoneyCountry(
        "US", "United States", (CurrencyEra("USD", "US dollar", "US dollars", "US${}", 1960, None),)
    ),
    MoneyCountry(
        "GB",
        "United Kingdom",
        (
            CurrencyEra(
                "GBP",
                "pound",
                "pounds",
                "£{}",
                1960,
                1970,
                note=(
                    "Until 15 February 1971 a pound was 20 shillings, or 240 pence. The pound "
                    "itself kept its value; only its parts changed."
                ),
                source_label="Royal Mint Museum",
                source_url="https://www.royalmintmuseum.org.uk/journal/history/decimalisation/",
                shillings=True,
            ),
            CurrencyEra(
                "GBP",
                "pound",
                "pounds",
                "£{}",
                1971,
                None,
                note=(
                    "Since 15 February 1971 a pound has been 100 pence. Before that it was "
                    "20 shillings, or 240 pence."
                ),
                source_label="Royal Mint Museum",
                source_url="https://www.royalmintmuseum.org.uk/journal/history/decimalisation/",
            ),
        ),
    ),
    MoneyCountry(
        "DE",
        "Germany",
        (
            CurrencyEra(
                "DEM",
                "German mark",
                "German marks",
                "{} marks",
                1960,
                2001,
                units_per_current=Decimal("1.95583"),
                sample_amount=100,
                note="Euro cash replaced the mark in 2002 at a fixed 1.95583 marks per euro.",
                source_label=_EURO_RATES_LABEL,
                source_url=_EURO_RATES_SOURCE,
            ),
            _euro(),
        ),
        caution_before=1991,
        caution="Before 1991 the mark, and its price record here, belong to West Germany.",
    ),
    MoneyCountry(
        "SE",
        "Sweden",
        (CurrencyEra("SEK", "krona", "kronor", "SEK {}", 1960, None, sample_amount=100),),
    ),
    MoneyCountry(
        "AU",
        "Australia",
        (
            CurrencyEra(
                "AUP",
                "Australian pound",
                "Australian pounds",
                "A£{}",
                1960,
                1965,
                units_per_current=Decimal("0.5"),
                note="On 14 February 1966 each Australian pound became two dollars.",
                source_label="National Museum of Australia",
                source_url="https://www.nma.gov.au/defining-moments/resources/decimal-currency",
                shillings=True,
            ),
            CurrencyEra("AUD", "Australian dollar", "Australian dollars", "A${}", 1966, None),
        ),
    ),
    MoneyCountry(
        "NO",
        "Norway",
        (
            CurrencyEra(
                "NOK",
                "Norwegian krone",
                "Norwegian kroner",
                "NOK {}",
                1960,
                None,
                sample_amount=100,
            ),
        ),
    ),
    MoneyCountry(
        "SG",
        "Singapore",
        (
            CurrencyEra(
                "MYBD",
                "Malayan dollar",
                "Malayan dollars",
                "M${}",
                1960,
                1966,
                note=(
                    "Singapore issued its own dollar on 12 June 1967, swapped one for one with "
                    "the shared Malayan dollar."
                ),
                source_label="Monetary Authority of Singapore",
                source_url="https://www.mas.gov.sg/currency/history-of-currency-in-singapore",
            ),
            CurrencyEra("SGD", "Singapore dollar", "Singapore dollars", "S${}", 1967, None),
        ),
    ),
    MoneyCountry(
        "CH",
        "Switzerland",
        (CurrencyEra("CHF", "Swiss franc", "Swiss francs", "CHF {}", 1960, None),),
    ),
    MoneyCountry(
        "NZ",
        "New Zealand",
        (
            CurrencyEra(
                "NZP",
                "New Zealand pound",
                "New Zealand pounds",
                "NZ£{}",
                1960,
                1966,
                units_per_current=Decimal("0.5"),
                note=(
                    "On 10 July 1967 dollars replaced pounds, shillings and pence. One dollar was "
                    "worth 10 shillings, so a pound became two dollars."
                ),
                source_label="NZHistory",
                source_url="https://nzhistory.govt.nz/nz-adopts-decimal-currency",
                shillings=True,
            ),
            CurrencyEra("NZD", "New Zealand dollar", "New Zealand dollars", "NZ${}", 1967, None),
        ),
    ),
    MoneyCountry(
        "DK",
        "Denmark",
        (
            CurrencyEra(
                "DKK", "Danish krone", "Danish kroner", "DKK {}", 1960, None, sample_amount=100
            ),
        ),
    ),
    MoneyCountry(
        "CA",
        "Canada",
        (CurrencyEra("CAD", "Canadian dollar", "Canadian dollars", "C${}", 1960, None),),
    ),
    MoneyCountry(
        "PL",
        "Poland",
        (
            CurrencyEra(
                "PLZ",
                "old złoty",
                "old złoty",
                "{} old złoty",
                1970,
                1994,
                units_per_current=Decimal(10000),
                minor_units=0,
                sample_amount=100000,
                note=(
                    "Prices ran away so fast around 1990 that Poland took four zeros off: on "
                    "1 January 1995, 10 000 old złoty became 1 new złoty."
                ),
                source_label="Act of 7 July 1994 on the złoty",
                source_url="https://eli.gov.pl/api/acts/DU/1994/386/text.html",
            ),
            CurrencyEra("PLN", "złoty", "złoty", "{} zł", 1995, None, sample_amount=100),
        ),
        caution_before=1990,
        caution=(
            "Before 1990 many Polish prices were set by the state and goods could be scarce, so "
            "official prices say less about what people could really buy."
        ),
    ),
    MoneyCountry(
        "IT",
        "Italy",
        (
            CurrencyEra(
                "ITL",
                "lira",
                "lire",
                "{} lire",
                1960,
                2001,
                units_per_current=Decimal("1936.27"),
                minor_units=0,
                sample_amount=10000,
                note="Euro cash replaced the lira in 2002 at a fixed 1936.27 lire per euro.",
                source_label=_EURO_RATES_LABEL,
                source_url=_EURO_RATES_SOURCE,
            ),
            _euro(),
        ),
    ),
    MoneyCountry(
        "ES",
        "Spain",
        (
            CurrencyEra(
                "ESP",
                "peseta",
                "pesetas",
                "{} pesetas",
                1960,
                2001,
                units_per_current=Decimal("166.386"),
                minor_units=0,
                sample_amount=1000,
                note="Euro cash replaced the peseta in 2002 at a fixed 166.386 pesetas per euro.",
                source_label=_EURO_RATES_LABEL,
                source_url=_EURO_RATES_SOURCE,
            ),
            _euro(),
        ),
    ),
    MoneyCountry(
        "PT",
        "Portugal",
        (
            CurrencyEra(
                "PTE",
                "escudo",
                "escudos",
                "{} escudos",
                1960,
                2001,
                units_per_current=Decimal("200.482"),
                minor_units=0,
                sample_amount=1000,
                note="Euro cash replaced the escudo in 2002 at a fixed 200.482 escudos per euro.",
                source_label=_EURO_RATES_LABEL,
                source_url=_EURO_RATES_SOURCE,
            ),
            _euro(),
        ),
    ),
    MoneyCountry(
        "NL",
        "Netherlands",
        (
            CurrencyEra(
                "NLG",
                "guilder",
                "guilders",
                "{} guilders",
                1960,
                2001,
                units_per_current=Decimal("2.20371"),
                sample_amount=10,
                note="Euro cash replaced the guilder in 2002 at a fixed 2.20371 guilders per euro.",
                source_label=_EURO_RATES_LABEL,
                source_url=_EURO_RATES_SOURCE,
            ),
            _euro(),
        ),
    ),
    MoneyCountry(
        "UA",
        "Ukraine",
        (
            CurrencyEra(
                "UAH",
                "hryvnia",
                "hryvnias",
                "₴{}",
                1997,
                None,
                sample_amount=100,
                note=(
                    "The hryvnia replaced the karbovanets in September 1996: 100 000 karbovanets "
                    "became 1 hryvnia. We start with its first full year."
                ),
                source_label="National Bank of Ukraine",
                source_url="https://bank.gov.ua/en/uah/uah-history",
            ),
        ),
    ),
    MoneyCountry(
        "CZ",
        "Czechia",
        (
            CurrencyEra(
                "CZK",
                "Czech koruna",
                "Czech korunas",
                "{} Kč",
                1993,
                None,
                sample_amount=100,
                note="Czechia has had its own koruna since 8 February 1993.",
                source_label="Czech National Bank",
                source_url="https://www.cnb.cz/en/about_cnb/100-years-of-the-koruna/",
            ),
        ),
    ),
    MoneyCountry(
        "TR",
        "Türkiye",
        (
            CurrencyEra(
                "TRL",
                "old lira",
                "old lira",
                "{} old lira",
                1960,
                2004,
                units_per_current=Decimal(1000000),
                minor_units=0,
                sample_amount=10000000,
                note=(
                    "On 1 January 2005 Türkiye took six zeros off its money: 1 000 000 old lira "
                    "became 1 new lira."
                ),
                source_label="Central Bank of the Republic of Türkiye",
                source_url="https://www3.tcmb.gov.tr/ytlkampanya/ytlsitedokuman/tcmb/5228ING.htm",
            ),
            CurrencyEra(
                "TRY", "Turkish lira", "Turkish lira", "₺{}", 2005, None, sample_amount=100
            ),
        ),
    ),
    MoneyCountry(
        "KR",
        "South Korea",
        (
            CurrencyEra(
                "KRH",
                "hwan",
                "hwan",
                "{} hwan",
                1960,
                1961,
                units_per_current=Decimal(10),
                minor_units=0,
                sample_amount=1000,
                note="On 10 June 1962 the won replaced the hwan: 10 hwan became 1 won.",
                source_label="Bank of Korea",
                source_url="https://www.bok.or.kr/eng/main/contents.do?menuNo=400118",
            ),
            CurrencyEra("KRW", "won", "won", "₩{}", 1962, None, minor_units=0, sample_amount=10000),
        ),
    ),
    MoneyCountry(
        "TH",
        "Thailand",
        (CurrencyEra("THB", "baht", "baht", "฿{}", 1960, None, sample_amount=100),),
    ),
    MoneyCountry(
        "CN",
        "China",
        (CurrencyEra("CNY", "yuan", "yuan", "CN¥{}", 1986, None, sample_amount=100),),
    ),
    MoneyCountry(
        "IN",
        "India",
        (CurrencyEra("INR", "rupee", "rupees", "₹{}", 1960, None, sample_amount=100),),
    ),
    MoneyCountry(
        "MX",
        "Mexico",
        (
            CurrencyEra(
                "MXP",
                "old peso",
                "old pesos",
                "{} old pesos",
                1960,
                1992,
                units_per_current=Decimal(1000),
                minor_units=0,
                sample_amount=100000,
                note=(
                    "On 1 January 1993 Mexico took three zeros off its money: 1000 old pesos "
                    "became 1 new peso."
                ),
                source_label="Banco de México",
                source_url=(
                    "https://www.banxico.org.mx/banknotes-and-coins/d/"
                    "%7BB8C0D87B-F55F-792A-A6C6-FC0F58CF2EA3%7D.pdf"
                ),
            ),
            CurrencyEra(
                "MXN", "Mexican peso", "Mexican pesos", "MX${}", 1993, None, sample_amount=100
            ),
        ),
    ),
    MoneyCountry(
        "ZA",
        "South Africa",
        (
            CurrencyEra(
                "ZAP",
                "South African pound",
                "South African pounds",
                "SA£{}",
                1960,
                1960,
                units_per_current=Decimal("0.5"),
                note="On 14 February 1961 the rand replaced the pound: 1 pound became 2 rand.",
                source_label="South African Reserve Bank",
                source_url=(
                    "https://www.resbank.co.za/en/home/what-we-do/banknotes-and-coin/"
                    "history-of-banknotes-and-coin"
                ),
                shillings=True,
            ),
            CurrencyEra("ZAR", "rand", "rand", "R {}", 1961, None, sample_amount=100),
        ),
    ),
)

MONEY_COUNTRIES: dict[str, MoneyCountry] = {country.iso2: country for country in _COUNTRIES}


@dataclass(frozen=True, slots=True)
class MoneyHistory:
    price_index: dict[str, dict[int, Decimal]]
    exchange_rates: dict[str, dict[int, Decimal]]
    # GDP per person in US dollars at the market rates of each year.
    income_usd: dict[str, dict[int, Decimal]]
    burger_prices: dict[str, dict[int, BurgerPrice]]

    def years(self, iso2: str) -> tuple[int, int]:
        series = self.price_index[iso2]
        return min(series), max(series)

    def usd_rate(self, iso2: str, year: int) -> Decimal | None:
        """Units of the money in use that year for one US dollar, averaged over the year."""

        if iso2 == "US":
            return Decimal(1)
        return self.exchange_rates.get(iso2, {}).get(year)

    def income_per_day(self, iso2: str, year: int) -> Decimal | None:
        """GDP per person and day in the money in use that year. Not a wage."""

        income = self.income_usd.get(iso2, {}).get(year)
        rate = self.usd_rate(iso2, year)
        return None if income is None or rate is None else income * rate / 365

    def burger(self, iso2: str, year: int) -> BurgerPrice | None:
        return self.burger_prices.get(iso2, {}).get(year)


@lru_cache(maxsize=1)
def load_money_history() -> MoneyHistory:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"), parse_float=Decimal)

    def series(name: str) -> dict[str, dict[int, Decimal]]:
        return {
            iso2: {int(year): Decimal(value) for year, value in years.items()}
            for iso2, years in payload[name].items()
        }

    return MoneyHistory(
        price_index=series("price_index"),
        exchange_rates=series("exchange_rates"),
        income_usd=series("income_usd"),
        burger_prices={
            iso2: {
                int(year): BurgerPrice(day, Decimal(price), scope == "euro_area")
                for year, (day, price, scope) in years.items()
            }
            for iso2, years in payload["burger_prices"].items()
        },
    )
