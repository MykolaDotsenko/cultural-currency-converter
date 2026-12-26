"""Rates of days, months and years gone by: one reading, one way to average, one answer."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby

from apps.exchange.cache import HistoricalSeriesGateway
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, FxSourcePolicy, RateSeriesGrouping
from apps.exchange.moments import Moment
from apps.exchange.old_rates import MONTHLY_POLICY, monthly_rate_since
from apps.exchange.providers.base import FxProviderUnsupportedPair
from apps.exchange.services import get_rate_series

# The same limits as for the conversion of one day: a rate older than that is another question.
_DAILY_GAP = timedelta(days=7)
_MONTHLY_GAP = timedelta(days=31)

BY_DAY = "day"
BY_MONTH = "month"
BY_YEAR = "year"


@dataclass(frozen=True, slots=True)
class RatePoint:
    """``of_month`` marks a rate that a source gives once a month, for its last day."""

    day: date
    rate: Decimal
    of_month: bool = False


@dataclass(frozen=True, slots=True)
class RateRow:
    """One line of the table: a day, or the average, lowest and highest of a month or a year."""

    moment: Moment
    rate: Decimal
    low: Decimal
    high: Decimal
    count: int = 1


@dataclass(frozen=True, slots=True)
class PastAnswer:
    rate: Decimal
    # The day the rate is from, or the last day that is in the average.
    day: date
    count: int = 1
    of_month: bool = False


@dataclass(frozen=True, slots=True)
class RateReader:
    """The rates of one pair. ``alive`` is the time in which both kinds of money were in use."""

    base: str
    quote: str
    alive: tuple[date, date]
    gateway: Callable[[], HistoricalSeriesGateway]
    today: date

    def read(self, first: date, last: date, grouping: RateSeriesGrouping) -> list[RatePoint]:
        """Rates between two days. Where the daily ones begin later, the monthly ones lead in."""

        first, last = max(first, self.alive[0]), min(last, self.alive[1], self.today)
        if first > last:
            return []
        points = self._ask(first, last, grouping, DEFAULT_SOURCE_POLICY)
        since = monthly_rate_since(self.base, self.quote)
        until = points[0].day - timedelta(days=1) if points else last
        if since is None or since > until or (until - first).days < _MONTHLY_GAP.days:
            return points
        early = self._ask(max(first, since), until, RateSeriesGrouping.DAILY, MONTHLY_POLICY)
        if grouping is RateSeriesGrouping.MONTH:
            early = [RatePoint(point.day.replace(day=1), point.rate, True) for point in early]
        return early + points

    def _ask(
        self, first: date, last: date, grouping: RateSeriesGrouping, policy: FxSourcePolicy
    ) -> list[RatePoint]:
        try:
            series = get_rate_series(
                base_currency=self.base,
                quote_currency=self.quote,
                start_date=first,
                end_date=last,
                gateway=self.gateway,
                grouping=grouping,
                policy=policy,
                current_date=self.today,
            ).series
        except FxProviderUnsupportedPair:
            return []
        monthly = policy == MONTHLY_POLICY
        return [RatePoint(point.observation_date, point.rate, monthly) for point in series.points]

    def around_year(self, year: int) -> list[RatePoint]:
        """Every day of a year, with the end of the year before for its first days."""

        return self.read(date(year - 1, 12, 1), date(year, 12, 31), RateSeriesGrouping.DAILY)


def working_days(points: Iterable[RatePoint]) -> list[RatePoint]:
    """Banks set no rate at the weekend; what a source gives for it only repeats Friday."""

    return [point for point in points if point.of_month or point.day.weekday() < 5]


def average(rates: Sequence[Decimal]) -> Decimal:
    return sum(rates, Decimal(0)) / len(rates)


def answer_at(moment: Moment, points: Sequence[RatePoint]) -> PastAnswer | None:
    """The rate of a day, or of the last day before it that has one; else the average."""

    if moment.is_day:
        before = [point for point in points if point.day <= moment.first]
        if not before:
            return None
        point = before[-1]
        gap = _MONTHLY_GAP if point.of_month else _DAILY_GAP
        if moment.first - point.day > gap:
            return None
        return PastAnswer(point.rate, point.day, of_month=point.of_month)
    inside = working_days(within(points, moment.first, moment.last))
    if not inside:
        return None
    return PastAnswer(
        average([point.rate for point in inside]),
        inside[-1].day,
        len(inside),
        all(point.of_month for point in inside),
    )


def within(points: Iterable[RatePoint], first: date, last: date) -> list[RatePoint]:
    return [point for point in points if first <= point.day <= last]


def rows_of(points: Sequence[RatePoint], step: str) -> list[RateRow]:
    """The points as the lines of a table, one for each day, month or year."""

    def moment(point: RatePoint) -> Moment:
        day = point.day
        if step == BY_DAY:
            return Moment.of(day)
        return Moment(day.year, day.month if step == BY_MONTH else 0)

    rows = []
    for key, group in groupby(points, key=moment):
        rates = [point.rate for point in group]
        rows.append(RateRow(key, average(rates), min(rates), max(rates), len(rates)))
    return rows
