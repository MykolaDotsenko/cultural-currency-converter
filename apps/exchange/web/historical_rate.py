"""The historical rate converter: a day, a month or a year, and the rates around it (ADR-055).

One reading of a whole year answers for the day, for its month and for the year, so moving between
them asks the source only once. Where no daily or monthly rate goes back so far, the yearly average
kept in the application answers instead and says so.
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django import forms
from django.core.cache import cache
from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import ngettext, pgettext
from django.views.decorators.http import require_safe

from apps.common.country_text import local_name, local_order
from apps.common.device_time import last_day_with_a_rate
from apps.common.number_text import bare_amount, group_thousands, lost_in_rounding, shorten_rate
from apps.countries.currency_list import OFTEN_CHOSEN
from apps.countries.models import Currency
from apps.countries.services import historical_currency_suggestion
from apps.culture.money_history import CurrencyEra
from apps.culture.rate_history import (
    RATE_COUNTRIES,
    in_todays_money,
    rate_years,
    value_in_year,
    year_rate,
)
from apps.culture.rate_teaser import money_country
from apps.culture.rates_through_time import VIEW_PLACES, RateQuestion
from apps.culture.rates_through_time_presentation import rates_url, what_it_bought
from apps.culture.time_machine import number_text
from apps.culture.time_machine_presentation import streets_over_years
from apps.exchange.cache import HistoricalSeriesGateway, LatestQuoteGateway
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, FxDomainError, RateSeriesGrouping
from apps.exchange.forms import parse_amount_text
from apps.exchange.moments import Moment, MomentChoices, years_before
from apps.exchange.providers.base import FxProvider, FxProviderError, FxProviderUnavailable
from apps.exchange.rate_past import (
    BY_DAY,
    BY_MONTH,
    BY_YEAR,
    PastAnswer,
    RatePoint,
    RateReader,
    RateRow,
    answer_at,
    average,
    rows_of,
    within,
    working_days,
)
from apps.exchange.rate_past_chart import draw_line, shares
from apps.exchange.web.common import is_htmx
from apps.exchange.web.live_rate import (
    chosen_places,
    new_marks,
    rate_line,
    readable_unit,
    sum_size,
)
from apps.exchange.web.old_money import first_day, money_then_text
from apps.exchange.web.remembered import remember_pair

logger = logging.getLogger("cultural_currency.exchange")

SidePlaces = tuple[tuple[str, str], tuple[str, str]]
LatestFactory = Callable[[], LatestQuoteGateway]
SeriesFactory = Callable[[], HistoricalSeriesGateway]

_DAY_IN_SECONDS = 24 * 60 * 60
SPAN_MONTH = "month"
SPAN_YEAR = "year"
SPAN_DECADE = "decade"
SPAN_ALL = "all"
SPAN_OWN = "own"
SPANS = (SPAN_MONTH, SPAN_YEAR, SPAN_DECADE, SPAN_ALL, SPAN_OWN)
STEPS = (BY_DAY, BY_MONTH, BY_YEAR)
_ASKED = (
    "amount",
    "source_currency",
    "source_country",
    "destination_currency",
    "destination_country",
    "choose",
    "places",
)
# More rows than this belong in the file and not on a screen.
_MOST_DAYS = 366


@dataclass(frozen=True, slots=True)
class Money:
    code: str
    name: str
    minor_units: int


@dataclass(frozen=True, slots=True)
class Line:
    """One row of the table on the page."""

    time: Moment
    label: str
    cells: tuple[str, ...]
    chosen: bool = False

    @property
    def moment(self) -> str:
        return self.time.iso

    @property
    def query(self) -> str:
        return self.time.query


@dataclass(frozen=True, slots=True)
class History:
    """The rates around the chosen time: a line, four figures and a table."""

    span: str
    title: str
    step: str = BY_YEAR
    head: tuple[str, ...] = ()
    rows: list[Line] = field(default_factory=list)
    charts: tuple[dict[str, object], ...] = ()
    # For the script: where each point stands, its name, its rate and the time it opens.
    points: list[list[object]] = field(default_factory=list)
    facts: list[tuple[str, str, str]] = field(default_factory=list)
    unit_text: str = ""
    note: str = ""
    source: str = ""
    # The same rows for a file: plain numbers and ISO dates.
    plain_head: tuple[str, ...] = ()
    plain: list[tuple[str, ...]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class HistoricalRate:
    moment: Moment
    chosen: dict[str, str]
    paid: Money | None = None
    got: Money | None = None
    sign: str = ""
    answer: str = ""
    rate_line: str = ""
    back_line: str = ""
    date_line: str = ""
    today_line: str = ""
    notes: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    other_reading: dict[str, str] | None = None
    bought: dict[str, str] | None = None
    # The first time these two have a rate for, when the chosen one has none.
    begins: Moment | None = None
    history: History | None = None
    # The rates have to be asked for, and this page was not allowed to wait for them.
    waiting: bool = False
    query: dict[str, str] = field(default_factory=dict)
    scene: dict[str, object] = field(default_factory=dict)

    @property
    def size(self) -> str:
        return sum_size(self.answer)

    @property
    def code(self) -> str:
        return self.got.code if self.got else self.chosen["destination_currency"]

    @property
    def jumps(self) -> list[tuple[int, Moment]]:
        return MomentChoices(self.moment, timezone.localdate()).jumps

    @property
    def kept_fields(self) -> list[tuple[str, str]]:
        """The question without the period of the table, for the form with a person's own dates."""

        return [
            (name, value)
            for name, value in self.query.items()
            if name not in {"span", "from", "to", "step"}
        ]

    @property
    def base_query(self) -> str:
        """The question without its time: every row of the table adds its own."""

        times = {"year", "month", "day", "span", "from", "to", "step"}
        return urlencode({name: text for name, text in self.query.items() if name not in times})

    @property
    def day_text(self) -> str:
        """The one day for the table of all currencies: the last of a month or a year."""

        return Moment.of(min(self.moment.last, last_day_with_a_rate())).text

    @property
    def script(self) -> dict[str, object]:
        """What the page changes by itself: the lists, the names of the money, the photographs."""

        money = {"source": self.paid, "destination": self.got}
        return self.scene | {
            "moment": self.moment.fields,
            "codes": {side: one.code for side, one in money.items() if one},
            "names": {
                side: local_name(one.name)
                for side, one in money.items()
                if one and one.code != self.chosen[f"{side}_currency"]
            },
        }

    @property
    def address(self) -> str:
        return f"{reverse('historical_rates')}?{urlencode(self.query)}"

    @property
    def file_address(self) -> str:
        return f"{reverse('historical_rates_file')}?{urlencode(self.query)}"

    @property
    def announcement(self) -> str:
        if not self.answer or self.got is None:
            return self.notes[0] if self.notes else ""
        return f"{self.moment.text}: {self.answer} {self.got.code}"


class _OnlyKept:
    """Stands in for the source on a page that must open at once: it has nothing to add."""

    def __getattr__(self, _name: str) -> Callable[..., object]:
        def refuse(*_args: object, **_kwargs: object) -> object:
            raise FxProviderUnavailable("Only kept rates were asked for.")

        return refuse


def kept_series() -> HistoricalSeriesGateway:
    provider: FxProvider = _OnlyKept()  # type: ignore[assignment]
    return HistoricalSeriesGateway(provider)


def _places(given: Mapping[str, str], chosen: Mapping[str, str]) -> SidePlaces:
    """The country behind each currency. Euros without a country still have a past."""

    before = str(given.get("places") or "").upper()[:5].split("-")

    def side(name: str) -> tuple[str, str]:
        country, code = chosen[f"{name}_country"], chosen[f"{name}_currency"]
        return country or money_country(code, prefer=before), code

    return side("source"), side("destination")


def _money_then(place: tuple[str, str], day: date) -> Currency | None:
    country, code = place
    suggested = historical_currency_suggestion(
        country_code=country, selected_currency_code=code, selected_date=day
    )
    if suggested is not None:
        code = suggested.suggested_currency_code
    return Currency.objects.filter(code=code).first()


def _money(currency: Currency) -> Money:
    return Money(currency.code, currency.name, currency.minor_units)


def _era_money(era: CurrencyEra) -> Money:
    # "FIM" for the markka before and after it lost two zeros: the code people know.
    return Money(era.code.split(" ")[0], era.name, era.minor_units)


def read_moment(given: Mapping[str, str]) -> Moment:
    """The chosen time: three lists, or the date of an older link, or one year ago."""

    last = last_day_with_a_rate()
    moment = Moment.read(given, last=last)
    if moment is None:
        try:
            day = date.fromisoformat(str(given.get("requested_date") or ""))
        except ValueError:
            day = years_before(last, 1)
        moment = Moment.of(min(day, last))
    return moment


def _read_range(given: Mapping[str, str], moment: Moment, today: date) -> tuple[date, date]:
    """The person's own range, put in order and kept out of the future."""

    def read(name: str, otherwise: date) -> date:
        try:
            return min(date.fromisoformat(str(given.get(name) or "")), today)
        except ValueError:
            return otherwise

    last = read("to", min(moment.last, today))
    first = read("from", years_before(last, 1))
    return (first, last) if first <= last else (last, first)


def _own_step(given: Mapping[str, str], first: date, last: date) -> str:
    step = str(given.get("step") or "")
    days = (last - first).days
    if step == BY_DAY and days > _MOST_DAYS:
        step = BY_MONTH
    if step in STEPS:
        return step
    return BY_DAY if days <= 62 else BY_MONTH if days <= 5 * 366 else BY_YEAR


class _Figures:
    """Rates of one table written alike: the same unit and the same number of decimals."""

    def __init__(self, base: str, quote: str, middle: Decimal, amount: Decimal | None) -> None:
        self.base, self.quote, self.amount = base, quote, amount
        self.unit = readable_unit(middle)
        self.back_unit = readable_unit(1 / middle)
        self._places = max(0, 3 - (middle * self.unit).adjusted())
        self._back_places = max(0, 3 - (self.back_unit / middle).adjusted())
        self._sum_places = 2 if amount and amount * middle < 1000 else 0

    def rate(self, value: Decimal) -> str:
        return group_thousands(f"{value * self.unit:.{self._places}f}")

    def back(self, value: Decimal) -> str:
        return group_thousands(f"{self.back_unit / value:.{self._back_places}f}")

    def worth(self, value: Decimal) -> str:
        return group_thousands(f"{self.amount * value:.{self._sum_places}f}") if self.amount else ""

    @property
    def unit_text(self) -> str:
        return f"{group_thousands(format(self.unit, 'f'))} {self.base}"

    @property
    def back_text(self) -> str:
        return f"{group_thousands(format(self.back_unit, 'f'))} {self.quote}"

    @property
    def sum_text(self) -> str:
        return f"{number_text(self.amount.normalize())} {self.base}" if self.amount else ""


def _percent(first: Decimal, last: Decimal) -> str:
    change = (last - first) / first * 100
    digits = 0 if abs(change) >= 100 else 1
    text = group_thousands(f"{abs(change):.{digits}f}")
    sign = "+" if change > 0 else "−" if change < 0 else ""  # noqa: RUF001 - a real minus sign
    return f"{sign}{text}%" if text.strip("0.,") else "0%"


def _facts(rows: list[RateRow], figures: _Figures, middle: Decimal) -> list[tuple[str, str, str]]:
    """Highest, lowest, average and change: what every table of rates is read for."""

    if len(rows) < 2:
        return []
    highest = max(rows, key=lambda row: row.rate)
    lowest = min(rows, key=lambda row: row.rate)
    first, last = rows[0], rows[-1]
    return [
        (_("Highest"), figures.rate(highest.rate), highest.moment.text),
        (_("Lowest"), figures.rate(lowest.rate), lowest.moment.text),
        (_("Average"), figures.rate(middle), f"{first.moment.text} – {last.moment.text}"),
        (
            _("Change"),
            _percent(first.rate, last.rate),
            f"{figures.rate(first.rate)} → {figures.rate(last.rate)}",
        ),
    ]


def _title(span: str, moment: Moment, points: list[RatePoint]) -> str:
    if span == SPAN_MONTH:
        return Moment(moment.year, moment.month or 1).text
    if span == SPAN_YEAR:
        return str(moment.year)
    return f"{points[0].day.year}–{points[-1].day.year}"


def _history(
    span: str,
    step: str,
    moment: Moment,
    points: list[RatePoint],
    figures_for: tuple[Money, Money, Decimal | None],
) -> History:
    """The line shows every point; the table gathers them into days, months or years."""

    paid, got, amount = figures_for
    middle = average([point.rate for point in points])
    figures = _Figures(paid.code, got.code, middle, amount)
    rows = rows_of(points, step)
    # The chosen day may have no rate of its own. The row its rate comes from is marked then.
    nearest = answer_at(moment, points) if step == BY_DAY and moment.is_day else None

    def chosen(row: RateRow) -> bool:
        if step == BY_DAY:
            return nearest is not None and row.moment.first == nearest.day
        if step == BY_MONTH:
            return (row.moment.year, row.moment.month) == (moment.year, moment.month)
        return row.moment.year == moment.year

    sums = (figures.sum_text,) if amount and amount != figures.unit else ()
    # One figure for a whole month has neither a lowest nor a highest.
    spread_known = any(row.count > 1 for row in rows)
    if step == BY_DAY:
        head = (_("Day"), figures.unit_text, figures.back_text, *sums)
        plain_head = ("date", f"{paid.code}/{got.code}", f"{got.code}/{paid.code}")
    else:
        name = _("Month") if step == BY_MONTH else _("Year")
        head = (name, _("Average"), *((_("Lowest"), _("Highest")) if spread_known else ()), *sums)
        plain_head = (step, "average", "lowest", "highest")

    lines, plain = [], []
    for row in rows:
        worth = (figures.worth(row.rate),) if sums else ()
        spread = (figures.rate(row.low), figures.rate(row.high)) if row.count > 1 else ("–", "–")
        cells = (figures.back(row.rate),) if step == BY_DAY else spread if spread_known else ()
        label = (
            date_format(row.moment.first, "D, j E" if step == BY_DAY else "F")
            if span in {SPAN_MONTH, SPAN_YEAR}
            else row.moment.text
        )
        lines.append(
            Line(
                row.moment,
                capfirst(label),
                (figures.rate(row.rate), *cells, *worth),
                chosen(row),
            )
        )
        numbers = (row.rate, 1 / row.rate) if step == BY_DAY else (row.rate, row.low, row.high)
        plain.append((row.moment.iso, *(shorten_plain(number) for number in numbers)))

    drawn = [(point.day, float(point.rate * figures.unit)) for point in points]
    monthly = span in {SPAN_DECADE, SPAN_ALL} or (span == SPAN_OWN and step != BY_DAY)

    def opens(point: RatePoint) -> Moment:
        return Moment(point.day.year, point.day.month) if monthly else Moment.of(point.day)

    several = len(drawn) > 1
    return History(
        span=span,
        title=(
            " – ".join(opens(points[place]).text for place in (0, -1))
            if span == SPAN_OWN
            else _title(span, moment, points)
        ),
        step=step,
        head=head,
        rows=lines,
        charts=draw_line(
            drawn,
            marked=moment.last if span != SPAN_YEAR or moment.month else None,
            label=lambda value: group_thousands(shorten_rate(Decimal(repr(value)))),
        )
        if several
        else (),
        points=[
            [*place, opens(point).text, figures.rate(point.rate), opens(point).iso]
            for place, point in zip(shares(drawn), points, strict=True)
        ]
        if several
        else [],
        facts=_facts(rows if monthly else rows_of(points, BY_DAY), figures, middle),
        unit_text=_("%(unit)s in %(money)s") % {"unit": figures.unit_text, "money": got.code},
        source=_("Reference rates of central banks, gathered by Frankfurter."),
        note=_("Far back a source gives one rate for each month.")
        if any(point.of_month for point in points)
        else "",
        plain_head=plain_head,
        plain=plain,
    )


def shorten_plain(value: Decimal) -> str:
    """Six digits for a file, written the same in every language."""

    places = max(0, 5 - value.adjusted())
    return bare_amount(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


@dataclass(frozen=True, slots=True)
class _Yearly:
    """The averages of every year for two countries, each in the money of its own year."""

    home: str
    there: str

    @property
    def years(self) -> range:
        return rate_years(self.home, self.there).all()

    def eras(self, year: int) -> tuple[CurrencyEra, CurrencyEra]:
        return RATE_COUNTRIES[self.home].era(year), RATE_COUNTRIES[self.there].era(year)

    def rate(self, year: int) -> Decimal:
        paid, _got = self.eras(year)
        crossed = in_todays_money(Decimal(1), paid) * year_rate(self.home, self.there, year)
        return value_in_year(crossed, RATE_COUNTRIES[self.there], year)

    def history(self, moment: Moment, amount: Decimal | None) -> History:
        """All years at once. Old money changes on the way, so each row names its own."""

        years = list(self.years)
        kinds = {self.eras(year) for year in years}
        steady = len(kinds) == 1
        line = {year: year_rate(self.home, self.there, year) for year in years}
        middle = average(list(line.values()))
        paid, got = (_era_money(era) for era in self.eras(years[-1]))
        figures = _Figures(paid.code, got.code, middle, amount)
        rows, plain = [], []
        for year in years:
            one, other = (_era_money(era) for era in self.eras(year))
            rate = self.rate(year)
            worth = (
                (f"{number_text(_rounded_sum(amount * rate, other))} {other.code}",)
                if amount
                else ()
            )
            rows.append(
                Line(
                    Moment(year),
                    str(year),
                    (rate_line(one.code, other.code, rate), *worth),
                    year == moment.year,
                )
            )
            plain.append((str(year), one.code, other.code, shorten_plain(rate)))
        rows.reverse()
        head: tuple[str, ...] = (_("Year"), _("Average rate"))
        if amount:
            head += (number_text(amount.normalize()),)
        table = [RateRow(Moment(year), value, value, value) for year, value in line.items()]
        drawn = [(date(year, 1, 1), float(value * figures.unit)) for year, value in line.items()]
        return History(
            span=SPAN_ALL,
            title=f"{years[0]}–{years[-1]}",
            head=head,
            rows=rows,
            charts=draw_line(
                drawn,
                marked=date(moment.year, 1, 1) if moment.year in line else None,
                label=lambda value: group_thousands(shorten_rate(Decimal(repr(value)))),
            ),
            points=[
                [*place, str(year), rate_line(*self.codes(year), self.rate(year)), str(year)]
                for place, year in zip(shares(drawn), years, strict=True)
            ],
            facts=_facts(table, figures, middle) if steady else [],
            unit_text=_("%(unit)s in %(money)s") % {"unit": figures.unit_text, "money": got.code},
            note=""
            if steady
            else _(
                "The line counts old money in the money that replaced it, so it does not break "
                "where the money changed. The table names the money of each year."
            ),
            source=_("Yearly averages of the World Bank."),
            plain_head=("year", "from", "to", "average"),
            plain=plain,
        )

    def codes(self, year: int) -> tuple[str, str]:
        paid, got = self.eras(year)
        return _era_money(paid).code, _era_money(got).code


def _yearly(places: SidePlaces) -> _Yearly | None:
    home, there = places[0][0], places[1][0]
    if home == there or not {home, there} <= RATE_COUNTRIES.keys():
        return None
    return _Yearly(home, there)


def _rounded_sum(value: Decimal, money: Money) -> Decimal:
    places = 0 if value >= 1000 else money.minor_units
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _amount(text: str, minor_units: int) -> tuple[Decimal | None, str]:
    if not text.strip():
        return None, ""
    try:
        return parse_amount_text(text, minor_units=minor_units), ""
    except forms.ValidationError as exc:
        return None, str(exc.messages[0])


def _date_line(moment: Moment, answer: PastAnswer) -> str:
    if moment.is_day:
        day = Moment.of(answer.day).text
        return (
            _("Rate for the month, set on %(day)s") if answer.of_month else _("Rate of %(day)s")
        ) % {"day": day}
    if answer.of_month:
        return _("Average for %(period)s") % {"period": _period_words(moment)}
    return ngettext(
        "Average for %(period)s, from %(count)s working day",
        "Average for %(period)s, from %(count)s working days",
        answer.count,
    ) % {"period": _period_words(moment), "count": answer.count}


def _period_words(moment: Moment) -> str:
    """Inside a sentence. English says "1986" alone, other languages may need the word "year"."""

    if moment.month:
        return moment.text
    return pgettext("a whole year inside a sentence", "%(year)s") % {"year": moment.year}


def _today_line(
    paid: Money, got: Money, rate: Decimal, latest: LatestFactory | None, now: datetime
) -> str:
    """How far today's rate is from that one. Only when both kinds of money still exist."""

    if latest is None:
        return ""
    if Currency.objects.filter(code__in={paid.code, got.code}, is_active=True).count() < 2:
        return ""
    try:
        kept = latest().stored(paid.code, got.code, DEFAULT_SOURCE_POLICY, now=now)
    except FxDomainError:
        return ""
    if kept is None:
        return ""
    return _("Today: %(rate)s (%(change)s)") % {
        "rate": rate_line(paid.code, got.code, kept.rate),
        "change": _percent(rate, kept.rate),
    }


def _then_lines(
    places: SidePlaces, asked: tuple[Currency, Currency], money: tuple[Money, Money], words: dict
) -> list[str]:
    lines = []
    for side, place, chosen, then in zip(
        ("source", "destination"), places, asked, money, strict=True
    ):
        if then.code != chosen.code and place[0] in RATE_COUNTRIES:
            lines.append(
                money_then_text(
                    side,
                    country=RATE_COUNTRIES[place[0]].name,
                    money=then.name,
                    code=then.code,
                    chosen=chosen.code,
                    **words,
                )
            )
    return lines


def _scene(moment: Moment, places: SidePlaces, chosen: Mapping[str, str]) -> dict[str, object]:
    """The street of that year for each country that is on the page."""

    photos: dict[str, object] = {}
    for side, (country, _code) in zip(("source", "destination"), places, strict=True):
        if chosen[f"{side}_country"] != country:
            continue
        photos[side] = next(
            (
                street
                for street in streets_over_years(country)
                if int(str(street.get("first", 0)))
                <= moment.year
                <= int(str(street.get("last", 0)))
            ),
            None,
        )
    return {"photos": photos}


def _query(given: Mapping[str, str], moment: Moment, span: str) -> dict[str, str]:
    query = {name: str(given.get(name) or "") for name in _ASKED}
    query |= {name: str(part) for name, part in moment.fields.items() if part}
    if span:
        query["span"] = span
    if query.get("span") == SPAN_OWN:
        query |= {name: str(given.get(name) or "") for name in ("from", "to", "step")}
    return {name: value for name, value in query.items() if value}


def _read_history(
    given: Mapping[str, str],
    span: str,
    moment: Moment,
    reader: RateReader,
    year_points: list[RatePoint],
    yearly: _Yearly | None,
    money: tuple[Money, Money, Decimal | None],
) -> History | None:
    year = moment.year
    step, points = BY_DAY, []
    if span == SPAN_ALL:
        if yearly is not None:
            return yearly.history(moment, money[2])
        step = BY_YEAR
        points = reader.read(date(1950, 1, 1), reader.today, RateSeriesGrouping.MONTH)
    elif span == SPAN_DECADE:
        # Five years before and four after, or the last ten when they have not come yet.
        first = min(year - 5, reader.today.year - 9)
        step = BY_YEAR
        points = reader.read(date(first, 1, 1), date(first + 9, 12, 31), RateSeriesGrouping.MONTH)
    elif span == SPAN_OWN:
        first_day_of_own, last_day_of_own = _read_range(given, moment, reader.today)
        step = _own_step(given, first_day_of_own, last_day_of_own)
        grouping = RateSeriesGrouping.DAILY if step == BY_DAY else RateSeriesGrouping.MONTH
        points = reader.read(first_day_of_own, last_day_of_own, grouping)
        if grouping is RateSeriesGrouping.DAILY:
            points = working_days(points)
    else:
        month = moment.month or 1
        shown = Moment(year, month) if span == SPAN_MONTH else Moment(year)
        step = BY_DAY if span == SPAN_MONTH else BY_MONTH
        points = [
            point
            for point in within(year_points, shown.first, shown.last)
            # A weekend is left out, unless it is the very day a person asked for.
            if point.of_month
            or point.day.weekday() < 5
            or (moment.is_day and point.day == moment.first)
        ]
    return _history(span, step, moment, points, money) if points else None


def historical_rate(
    given: Mapping[str, str],
    *,
    series: SeriesFactory,
    latest: LatestFactory | None = None,
    now: datetime | None = None,
    kept_only: bool = False,
) -> HistoricalRate:
    """The chosen sum at the chosen time, and the rates around it.

    With ``kept_only`` no source is asked: what is missing then makes the answer a waiting one.
    """

    moment = read_moment(given)
    chosen, base, there = chosen_places(given, in_use=False)
    asked_span = str(given.get("span") or "")
    if asked_span == SPAN_OWN and given.get("from") and given.get("to"):
        # The table always stands around the chosen time, so other dates take that time along.
        first, last = _read_range(given, moment, last_day_with_a_rate())
        if moment.last < first or moment.first > last:
            moment = Moment.of(last)
    usual_span = SPAN_MONTH if moment.month else SPAN_YEAR
    span = asked_span if asked_span in SPANS else usual_span
    query = _query(given, moment, asked_span if asked_span in SPANS else "")
    if base is None or there is None:
        return HistoricalRate(moment, chosen, notes=[_("Choose two currencies.")], query=query)

    places = _places(given, chosen)
    scene = _scene(moment, places, chosen)
    paid, got = (_money_then(place, moment.middle) for place in places)
    amount, note = _amount(str(given.get("amount") or "")[:64], base.minor_units)
    notes = [note] if note else []
    today = last_day_with_a_rate()
    yearly = _yearly(places)

    answer, reader, points, lost = None, None, [], False
    if paid is not None and got is not None and paid.code != got.code:
        alive = (
            max(money.active_from or date.min for money in (paid, got)),
            min(money.active_to or date.max for money in (paid, got)),
        )
        reader = RateReader(paid.code, got.code, alive, kept_series if kept_only else series, today)
        try:
            points = reader.around_year(moment.year)
            answer = answer_at(moment, points)
        except FxProviderError as exc:
            lost = True
            if not kept_only:
                logger.warning(
                    "historical_rate_unavailable",
                    extra={"dependency": "fx", "error_code": exc.__class__.__name__},
                )
        if kept_only and answer is None:
            return HistoricalRate(moment, chosen, waiting=True, query=query, scene=scene)

    if paid is not None and got is not None and paid.code == got.code:
        same = Money(paid.code, paid.name, paid.minor_units)
        return HistoricalRate(
            moment,
            chosen,
            paid=same,
            got=same,
            sign="=" if amount else "",
            answer=number_text(amount.normalize()) if amount else "",
            date_line=moment.text,
            notes=[*notes, _("Both sides used the same money then.")],
            lines=_then_lines(
                places,
                (base, there),
                (same, same),
                {"amount": number_text(amount.normalize()), "day": moment.text},
            )
            if amount
            else [],
            query=query,
            scene=scene,
        )

    money: tuple[Money, Money] | None = None
    rate = Decimal(0)
    date_line = ""
    if answer is not None and paid is not None and got is not None:
        money, rate = (_money(paid), _money(got)), answer.rate
        date_line = _date_line(moment, answer)
        if moment.is_day and answer.day != moment.first and not answer.of_month:
            notes.append(
                _("Banks set no rate on %(asked)s, so this is the last one before it.")
                % {"asked": date_format(moment.first, "l, j E")}
            )
    elif yearly is not None and moment.year in yearly.years:
        one, other = yearly.eras(moment.year)
        money, rate = (_era_money(one), _era_money(other)), yearly.rate(moment.year)
        date_line = _("Average for %(period)s") % {"period": _period_words(Moment(moment.year))}
        if lost:
            notes.append(_("The rates of single days could not be loaded, so this is the year."))
        elif moment.month:
            notes.append(_("We have no rates of single days so far back, so this is the year."))
        span = SPAN_ALL

    if money is None:
        return _without_a_rate(
            HistoricalRate(moment, chosen, notes=notes, query=query, scene=scene), places, lost
        )

    history = None
    if span == SPAN_ALL and yearly is not None:
        history = yearly.history(moment, amount)
    elif reader is not None:
        try:
            history = _read_history(given, span, moment, reader, points, yearly, (*money, amount))
        except FxProviderError:
            if kept_only:
                return HistoricalRate(moment, chosen, waiting=True, query=query, scene=scene)
            notes.append(_("The table of these dates could not be loaded. Try again in a minute."))
        if history is None:
            # The dates around the answer are here already, so the table never leaves an empty place.
            if not notes:
                notes.append(_("There are no rates for these dates."))
            history = _read_history(
                given, usual_span, moment, reader, points, yearly, (*money, amount)
            )

    paid_then, got_then = money
    words = {"amount": number_text(amount.normalize()) if amount else "", "day": moment.text}
    result = amount * rate if amount else None
    shown = (
        result.quantize(Decimal(1).scaleb(-got_then.minor_units), rounding=ROUND_HALF_UP)
        if result is not None
        else None
    )
    smallest = lost_in_rounding(amount, shown) if amount and shown is not None else ""
    era_home = RATE_COUNTRIES.get(places[0][0])
    abroad = RATE_COUNTRIES.get(places[1][0])
    other_reading = None
    if (
        amount
        and yearly is not None
        and era_home is not None
        and paid_then.code != base.code
        and base.code == era_home.current_era.code
        and moment.year in yearly.years
    ):
        question = RateQuestion(
            VIEW_PLACES,
            yearly.home,
            yearly.there,
            moment.year,
            yearly.years[-1],
            amount,
            money=base.code,
        )
        other_reading = {
            "href": rates_url(question),
            "label": _("What if you mean %(amount)s %(chosen)s?")
            % {"amount": words["amount"], "chosen": base.code},
        }
    return HistoricalRate(
        moment,
        chosen,
        paid=paid_then,
        got=got_then,
        sign="" if shown is None else "<" if smallest else "≈",
        answer="" if shown is None else smallest or group_thousands(format(shown, "f")),
        rate_line=rate_line(paid_then.code, got_then.code, rate),
        back_line=rate_line(got_then.code, paid_then.code, 1 / rate),
        date_line=date_line,
        today_line=_today_line(paid_then, got_then, rate, latest, now or datetime.now(UTC)),
        notes=notes,
        lines=_then_lines(places, (base, there), money, words) if amount else [],
        other_reading=other_reading,
        bought=what_it_bought(abroad, moment.year, result) if abroad and result else None,
        history=history,
        query=query,
        scene=scene,
    )


def _without_a_rate(past: HistoricalRate, places: SidePlaces, lost: bool) -> HistoricalRate:
    """No figure, but the reason and the nearest way on."""

    if lost:
        note, begins = _("We could not load this rate. Please try again in a minute."), None
    else:
        found = first_day(*places)
        begins = Moment.of(found[0]) if found and found[0] > past.moment.first else None
        note = (
            _("The rates for these two begin on %(day)s.") % {"day": begins.text}
            if begins
            else _("We have no rate for these two at that time.")
        )
    return HistoricalRate(
        past.moment,
        past.chosen,
        notes=[*past.notes, note],
        begins=begins,
        query=past.query,
        scene=past.scene,
    )


def past_context(past: HistoricalRate, request: HttpRequest) -> dict[str, object]:
    """What the templates need around the answer. ``span`` names the pressed period."""

    given = request.GET if request.method in {"GET", "HEAD"} else request.POST
    today = last_day_with_a_rate()
    first, last = _read_range(given, past.moment, today)
    pressed = past.history.span if past.history else ""
    money = (
        (past.paid.code, past.got.code)
        if past.paid and past.got
        else (past.chosen["source_currency"], past.chosen["destination_currency"])
    )
    return {
        "past": past,
        "past_marks": new_marks(request, *money),
        "past_spans": [
            {"key": key, "label": label, "pressed": key == pressed}
            for key, label in (
                (SPAN_MONTH, _("Month")),
                (SPAN_YEAR, _("Year")),
                (SPAN_DECADE, _("10 years")),
                (SPAN_ALL, _("All years")),
                (SPAN_OWN, _("Own dates")),
            )
        ],
        "past_range": {"from": first.isoformat(), "to": last.isoformat(), "max": today.isoformat()},
        "past_step": str(given.get("step") or "") or BY_MONTH,
        "past_steps": [
            (BY_DAY, _("every day")),
            (BY_MONTH, _("averages of months")),
            (BY_YEAR, _("averages of years")),
        ],
    }


@require_safe
def historical_rate_view(
    request: HttpRequest, *, build_series: SeriesFactory, build_latest: LatestFactory
) -> HttpResponse:
    """The answer and the table for the form around them, without the rest of the page."""

    past = historical_rate(request.GET, series=build_series, latest=build_latest)
    response = render(request, "components/converter/past_answer.html", past_context(past, request))
    response["Cache-Control"] = "private, no-store"
    chosen = past.chosen
    if past.paid and Currency.objects.filter(
        code__in={chosen["source_currency"], chosen["destination_currency"]}, is_active=True
    ).count() == len({chosen["source_currency"], chosen["destination_currency"]}):
        remember_pair(request, response, chosen)
    return response


@require_safe
def historical_file_view(request: HttpRequest, *, build_series: SeriesFactory) -> HttpResponse:
    """The table on the screen as a CSV file."""

    past = historical_rate(request.GET, series=build_series)
    if past.history is None or past.paid is None or past.got is None:
        raise Http404
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    name = f"{past.paid.code}-{past.got.code}-{past.history.span}-{past.moment.iso}.csv".lower()
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex"
    writer = csv.writer(response)
    writer.writerow(past.history.plain_head)
    writer.writerows(past.history.plain)
    return response


@require_safe
def historical_table_view(
    request: HttpRequest, *, build_provider: Callable[[], FxProvider]
) -> HttpResponse:
    """Every currency we know against one, on one day."""

    moment = read_moment(request.GET)
    day = min(moment.last, last_day_with_a_rate())
    chosen, base, _there = chosen_places(request.GET, in_use=False)
    places = _places(request.GET, chosen)
    paid = _money_then(places[0], day) if base is not None else None
    rows, note = [], ""
    if paid is None:
        note = _("Choose two currencies.")
    else:
        alive = Currency.objects.filter(
            Q(active_from__isnull=True) | Q(active_from__lte=day),
            Q(active_to__isnull=True) | Q(active_to__gte=day),
        ).exclude(code=paid.code)
        names = {money.code: money.name for money in alive}
        # A past day keeps its rates, so one person's question answers the next one's.
        key = f"rates-of-a-day:{paid.code}:{day.isoformat()}"
        table: dict[str, Decimal] = cache.get(key) or {}
        try:
            if not table:
                found = build_provider().quotes_on(
                    paid.code, sorted(names), day, DEFAULT_SOURCE_POLICY
                )
                table = {code: quote.rate for code, quote in found.items() if code in names}
                cache.set(key, table, _DAY_IN_SECONDS)
        except FxProviderError as exc:
            logger.warning(
                "historical_table_unavailable",
                extra={"dependency": "fx", "error_code": exc.__class__.__name__},
            )
            note = _("We could not load this rate. Please try again in a minute.")
        often = {code: place for place, code in enumerate(OFTEN_CHOSEN)}
        order = sorted(
            table, key=lambda code: (often.get(code, len(often)), local_order(names[code]))
        )
        rows = [
            {
                "name": capfirst(local_name(names[code])),
                "code": code,
                "rate": rate_line(paid.code, code, table[code]),
                "back": rate_line(code, paid.code, 1 / table[code]),
            }
            for code in order
        ]
        if not rows and not note:
            note = _("No bank rates are known for that day.")
    response = render(
        request,
        "components/converter/past_table.html",
        {
            "rows": rows,
            "note": note,
            "day": Moment.of(day).text,
            "money": paid.code if paid else "",
        },
    )
    response["Cache-Control"] = "private, max-age=3600"
    return response


def opening_past(
    request: HttpRequest, given: Mapping[str, str], *, latest: LatestFactory, series: SeriesFactory
) -> HistoricalRate:
    """For the page itself. It opens at once with what is kept here and the script asks for more.

    A question in the address, or a form sent without scripts, waits for its answer.
    """

    asked = not is_htmx(request) and (request.method == "POST" or "year" in request.GET)
    return historical_rate(given, series=series, latest=latest, kept_only=not asked)
