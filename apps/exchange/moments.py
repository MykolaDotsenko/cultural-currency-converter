"""When a rate is asked for: one day, a whole month or a whole year."""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from django.utils.formats import date_format

# The first year of the list. Our earliest rates begin a few years later.
FIRST_YEAR = 1950


@dataclass(frozen=True, slots=True)
class Moment:
    """``month`` and ``day`` are zero when the whole year or the whole month is meant."""

    year: int
    month: int = 0
    day: int = 0

    @classmethod
    def of(cls, day: date) -> Moment:
        return cls(day.year, day.month, day.day)

    @classmethod
    def read(cls, given: Mapping[str, object], *, last: date) -> Moment | None:
        """The three fields of a form, or nothing without a year.

        A day that the month does not have becomes its last one, as 31 June in three lists does.
        A time that has not come yet becomes the newest one of the same length.
        """

        def number(name: str, highest: int) -> int:
            text = str(given.get(name) or "")
            value = int(text) if text.isdecimal() and len(text) <= 4 else 0
            return value if value <= highest else 0

        year, month, day = number("year", 9999), number("month", 12), number("day", 31)
        if year < 1000:
            return None
        if month and day:
            day = min(day, monthrange(year, month)[1])
        moment = cls(year, month, day if month else 0)
        if moment.first <= last:
            return moment
        return cls(last.year, last.month if month else 0, last.day if moment.day else 0)

    @property
    def is_day(self) -> bool:
        return bool(self.day)

    @property
    def first(self) -> date:
        return date(self.year, self.month or 1, self.day or 1)

    @property
    def last(self) -> date:
        month = self.month or 12
        return date(self.year, month, self.day or monthrange(self.year, month)[1])

    @property
    def middle(self) -> date:
        """The day whose money stands for the whole time."""

        return date(self.year, self.month or 6, self.day or 15)

    @property
    def fields(self) -> dict[str, int]:
        return {"year": self.year, "month": self.month, "day": self.day}

    @property
    def query(self) -> str:
        return "&".join(f"{name}={part}" for name, part in self.fields.items() if part)

    @property
    def iso(self) -> str:
        """1986, 1986-03 or 1986-03-14."""

        return "-".join(
            f"{part:0{width}d}"
            for part, width in ((self.year, 4), (self.month, 2), (self.day, 2))
            if part
        )

    @property
    def text(self) -> str:
        if self.day:
            return date_format(self.first, "j E Y")
        return date_format(self.first, "F Y") if self.month else str(self.year)


def years_before(day: date, years: int) -> date:
    # 29 February has no twin in most years.
    return day.replace(year=day.year - years, day=min(day.day, 28) if day.month == 2 else day.day)


@dataclass(frozen=True, slots=True)
class MomentChoices:
    """Three lists: the day, the month and the year, with a whole month and a whole year in them."""

    chosen: Moment
    today: date

    @property
    def days(self) -> range:
        return range(1, 32)

    @property
    def months(self) -> list[tuple[int, str]]:
        return [
            (month, date_format(date(self.today.year, month, 1), "F")) for month in range(1, 13)
        ]

    @property
    def years(self) -> list[int]:
        years = list(range(self.today.year, FIRST_YEAR - 1, -1))
        # An old link may name a year before the list.
        return years if self.chosen.year in years else [*years, self.chosen.year]

    @property
    def jumps(self) -> list[tuple[int, Moment]]:
        """Today's date some years ago, for one press instead of three lists."""

        return [(years, Moment.of(years_before(self.today, years))) for years in (1, 5, 10, 25, 50)]
