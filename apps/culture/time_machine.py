"""Compose one trip through time: what a sum meant in a country in a given year.

A trip uses the ratio of two yearly consumer price indexes and, where a country changed its
money, the official fixed rate. Results are estimates of ordinary shop prices. Income is the whole
economy divided by everyone in it, never a wage or one person's life, and countries are never ranked.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.common.counts import about_days_text, about_months_text, about_years_text
from apps.common.data_text import money_words
from apps.common.number_text import group_thousands
from apps.countries.travel_notice import may_be_suggested
from apps.culture.money_history import (
    MONEY_COUNTRIES,
    BurgerPrice,
    CurrencyEra,
    MoneyCountry,
    load_money_history,
)
from apps.culture.period_photos import PERIOD_PHOTOS

DIRECTION_THEN = "then"
DIRECTION_NOW = "now"
# Guesses travel in links, so they stay short whole numbers.
MAX_GUESS = 1_000_000_000
# Before 1991 the zloty lost its value too fast for a sum to be guessed.
_DAILY_FIRST_YEAR = {"PL": 1991}


@dataclass(frozen=True, slots=True)
class BurgerView:
    then: BurgerPrice
    now: BurgerPrice
    then_count: Decimal
    now_count: Decimal


@dataclass(frozen=True, slots=True)
class JourneyView:
    """The same sum carried across a border in that year, and again today."""

    country: MoneyCountry
    era: CurrencyEra
    exchanged_then: Decimal
    exchanged_then_today: Decimal
    today_year: int
    home_today: Decimal
    exchanged_today: Decimal

    @property
    def reach(self) -> Decimal:
        """How far the money went there then, compared with today."""

        return self.exchanged_then_today / self.exchanged_today


@dataclass(frozen=True, slots=True)
class IncomeView:
    """The same shopping measured in days of the country's income per person, then and now."""

    per_day_then: Decimal
    per_day_now: Decimal
    days_then: Decimal
    days_now: Decimal

    @property
    def weight(self) -> Decimal:
        """How much heavier the sum weighed on income then than it does now."""

        return self.days_then / self.days_now


@dataclass(frozen=True, slots=True)
class TimeTrip:
    country: MoneyCountry
    year: int
    today_year: int
    direction: str
    era: CurrencyEra
    amount_then: Decimal
    amount_now: Decimal
    price_factor: Decimal
    yearly_percent: Decimal


def year_range(iso2: str) -> tuple[int, int]:
    """Years a traveller may choose: every indexed year before the latest one."""

    first, last = load_money_history().years(iso2)
    return first, last - 1


def build_trip(country: MoneyCountry, *, year: int, amount: Decimal, direction: str) -> TimeTrip:
    history = load_money_history()
    index = history.price_index[country.iso2]
    first, today_year = history.years(country.iso2)
    if not first <= year < today_year:
        raise ValueError("The year is outside the reviewed price record.")
    if amount <= 0:
        raise ValueError("A trip needs a positive amount.")
    era = country.era(year)
    price_factor = index[today_year] / index[year]
    if direction == DIRECTION_NOW:
        amount_now = amount
        amount_then = amount / price_factor * era.units_per_current
    else:
        amount_then = amount
        amount_now = amount / era.units_per_current * price_factor
    yearly = (price_factor ** (Decimal(1) / Decimal(today_year - year)) - 1) * 100
    return TimeTrip(
        country=country,
        year=year,
        today_year=today_year,
        direction=direction,
        era=era,
        amount_then=amount_then,
        amount_now=amount_now,
        price_factor=price_factor,
        yearly_percent=yearly,
    )


@dataclass(frozen=True, slots=True)
class YearChange:
    percent: Decimal
    steepest: bool


def year_change(iso2: str, year: int) -> YearChange | None:
    """How much shop prices moved from the year before, and whether no other year beat it."""

    index = load_money_history().price_index[iso2]
    changes = {
        later: (index[later] / index[later - 1] - 1) * 100 for later in index if later - 1 in index
    }
    if year not in changes:
        return None
    return YearChange(changes[year], changes[year] == max(changes.values()))


def build_burger_view(trip: TimeTrip) -> BurgerView | None:
    history = load_money_history()
    then = history.burger(trip.country.iso2, trip.year)
    now = history.burger(trip.country.iso2, trip.today_year)
    if then is None or now is None:
        return None
    return BurgerView(
        then=then,
        now=now,
        then_count=trip.amount_then / then.price,
        now_count=trip.amount_now / now.price,
    )


def build_income_view(trip: TimeTrip) -> IncomeView | None:
    history = load_money_history()
    then = history.income_per_day(trip.country.iso2, trip.year)
    now = history.income_per_day(trip.country.iso2, trip.today_year)
    if then is None or now is None:
        return None
    return IncomeView(then, now, trip.amount_then / then, trip.amount_now / now)


def first_burger_year(iso2: str) -> int | None:
    prices = load_money_history().burger_prices.get(iso2)
    return min(prices) if prices else None


def journey_years(home: str, there: str) -> tuple[int, int] | None:
    """The first and last year a sum can be carried between two countries."""

    history = load_money_history()
    if home == there:
        return None
    _first, home_last = year_range(home)
    _first, there_last = year_range(there)
    last = min(home_last, there_last)
    years = [
        year
        for year in range(1960, last + 1)
        if history.usd_rate(home, year) is not None
        and history.usd_rate(there, year) is not None
        and year in history.price_index[home]
        and year in history.price_index[there]
    ]
    return (years[0], years[-1]) if years else None


def build_journey(trip: TimeTrip, there: MoneyCountry) -> JourneyView | None:
    history = load_money_history()
    home = trip.country.iso2
    years = journey_years(home, there.iso2)
    if years is None or not years[0] <= trip.year <= years[1]:
        return None
    today = min(history.years(home)[1], history.years(there.iso2)[1])
    rates = {
        (iso2, year): history.usd_rate(iso2, year)
        for iso2 in (home, there.iso2)
        for year in (trip.year, today)
    }
    if any(rate is None for rate in rates.values()):
        return None

    def cross(amount: Decimal, year: int) -> Decimal:
        home_rate, there_rate = rates[home, year], rates[there.iso2, year]
        assert home_rate is not None and there_rate is not None
        return amount / home_rate * there_rate

    home_index = history.price_index[home]
    there_index = history.price_index[there.iso2]
    era = there.era(trip.year)
    exchanged_then = cross(trip.amount_then, trip.year)
    home_today = (
        trip.amount_then / trip.era.units_per_current * home_index[today] / home_index[trip.year]
    )
    return JourneyView(
        country=there,
        era=era,
        exchanged_then=exchanged_then,
        exchanged_then_today=(
            exchanged_then / era.units_per_current * there_index[today] / there_index[trip.year]
        ),
        today_year=today,
        home_today=home_today,
        exchanged_today=cross(home_today, today),
    )


def sample_amount(country: MoneyCountry, year: int) -> Decimal:
    """A round sum an ordinary person might have carried that year.

    One amount per currency is enough except where prices ran away inside its lifetime: 100 000
    old złoty was a week's shopping in 1992 and a fortune in 1972.
    """

    amount = Decimal(country.era(year).sample_amount)
    ceiling = 40 * country.current_era.sample_amount
    while (
        build_trip(country, year=year, amount=amount, direction=DIRECTION_THEN).amount_now > ceiling
    ):
        amount /= 10
    return amount


def rounded(value: Decimal, *, digits: int = 3, minor_units: int = 2) -> Decimal:
    """Round an estimate to a few significant digits, so it never looks more exact than it is."""

    if value == 0:
        return value
    exponent = max(value.adjusted() - digits + 1, -minor_units)
    return value.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP)


def number_text(value: Decimal) -> str:
    text = f"{value:f}"
    if "." in text:
        whole, fraction = text.split(".")
        text = whole if not fraction.strip("0") else f"{whole}.{fraction}"
        if fraction.strip("0") and len(fraction) == 1:
            text += "0"
    return group_thousands(text)


def estimate_text(value: Decimal, era: CurrencyEra) -> str:
    # Cents on a sum above twenty would suggest a precision a price index does not have.
    amount = rounded(value, minor_units=0 if value >= 20 else era.minor_units)
    if amount == 0:
        smallest = Decimal(1).scaleb(-era.minor_units)
        return _("under %(amount)s") % {
            "amount": money_words(era.template, smallest, number_text(smallest))
        }
    return money_words(era.template, amount, number_text(amount))


def exact_text(value: Decimal, era: CurrencyEra) -> str:
    return money_words(era.template, value, number_text(value.normalize()))


def ratio_text(value: Decimal) -> str:
    """A plain multiple such as ``6.3`` or ``24``, without the padding money needs."""

    amount = rounded(value, digits=2, minor_units=1)
    return group_thousands(f"{amount:f}".removesuffix(".0"))


def income_time_text(days: Decimal) -> str:
    """Days of income in the unit a person would use."""

    if days < Decimal("0.095"):
        return _("under a tenth of a day")
    if days < Decimal("0.95"):
        return _("about %(f)s%% of a day") % {
            "f": f"{rounded(days * 100, digits=2, minor_units=0):f}"
        }
    if days < 60:
        text = ratio_text(days)
        return about_days_text(text)
    if days < 730:
        return about_months_text(ratio_text(days / 365 * 12))
    return about_years_text(ratio_text(days / 365))


def shilling_text(amount: Decimal) -> str:
    """Spell a pound sum the way people counted it before decimal money."""

    pence = int((amount * 240).to_integral_value(rounding=ROUND_HALF_UP))
    pounds, rest = divmod(pence, 240)
    shillings, pence = divmod(rest, 12)
    parts = (
        pounds and ngettext("%(count)s pound", "%(count)s pounds", pounds) % {"count": pounds},
        shillings
        and ngettext("%(count)s shilling", "%(count)s shillings", shillings) % {"count": shillings},
        pence and ngettext("%(count)s penny", "%(count)s pence", pence) % {"count": pence},
    )
    return ", ".join(part for part in parts if part)


@dataclass(frozen=True, slots=True)
class DailyTrip:
    country: MoneyCountry
    year: int
    amount: Decimal
    options: tuple[int, ...]
    answer: int


def _pick(seed: object, purpose: str, size: int) -> int:
    digest = hashlib.sha256(f"{purpose}:{seed}".encode()).digest()
    return int.from_bytes(digest[:8]) % size


@lru_cache(maxsize=1)
def _daily_stages() -> tuple[tuple[MoneyCountry, int, int], ...]:
    """Countries and the years a photograph of ours really shows, so the past is seen as well."""

    stages = []
    for photo in PERIOD_PHOTOS:
        first = max(photo.first_year, year_range(photo.country_code)[0])
        first = max(first, _DAILY_FIRST_YEAR.get(photo.country_code, first))
        if first <= photo.last_year and may_be_suggested(photo.country_code):
            stages.append((MONEY_COUNTRIES[photo.country_code], first, photo.last_year))
    return tuple(stages)


def daily_trip(day: date) -> DailyTrip:
    """The same trip for everyone on one day, and another country the next day."""

    stages = _daily_stages()
    country, first, last = stages[day.toordinal() % len(stages)]
    year = first + _pick(day, "year", last - first + 1)
    amount = Decimal(country.era(year).sample_amount)
    return sample_trip(country, year, amount, shape=_pick(day, "options", 3))


def friend_trip(trip: TimeTrip) -> DailyTrip | None:
    """The question behind any trip, or nothing when three fair answers do not exist."""

    amount = rounded(trip.amount_then, minor_units=trip.era.minor_units)
    if amount <= 0:
        return None
    shape = _pick(f"{trip.country.iso2}:{trip.year}:{amount:f}", "options", 3)
    question = sample_trip(trip.country, trip.year, amount, shape=shape)
    fair = len(set(question.options)) == 3 and max(question.options) <= MAX_GUESS
    return question if fair else None


def sample_trip(country: MoneyCountry, year: int, amount: Decimal, *, shape: int) -> DailyTrip:
    trip = build_trip(country, year=year, amount=amount, direction=DIRECTION_THEN)
    # The true value may be the smallest, the middle or the largest choice.
    factors = (("1", "2.4", "5"), ("0.4", "1", "2.4"), ("0.2", "0.45", "1"))[shape]
    minor_units = 0 if trip.amount_now >= 5 else 1
    if minor_units:
        factors = ("1", "2.4", "5")
    options = tuple(
        int(max(rounded(trip.amount_now * Decimal(factor), digits=2, minor_units=0), Decimal(1)))
        for factor in factors
    )
    return DailyTrip(country, year, amount, options, options[factors.index("1")])
