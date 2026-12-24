"""Public holidays near a date, with the days of one holiday joined into one period."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from django.utils import timezone
from django.utils.translation import gettext_lazy

from apps.countries.models import Country
from apps.culture.models import PublicHolidayObservation
from apps.culture.public_holidays import MARK_TYPES, REGIONAL

# A holiday that begins inside the window is shown to its end.
_LONGEST_HOLIDAY = timedelta(days=14)
_SATURDAY = 5

_NOTES = {
    MARK_TYPES["tentative"]: gettext_lazy("The date may move by a day or two"),
    MARK_TYPES["customary"]: gettext_lazy("Not a public holiday, but many places close"),
    MARK_TYPES["in_lieu"]: gettext_lazy("Day off in place of the weekend"),
}


# Inside the class below ``date`` is the name of a field.
type Day = date


@dataclass(frozen=True, slots=True)
class PublicHolidayContextItem:
    date: Day
    name: str
    holiday_types: tuple[str, ...]
    source_name: str
    source_url: str
    end_date: Day | None = None

    @property
    def last_day(self) -> Day:
        return self.end_date or self.date

    @property
    def note(self) -> str:
        """What a visitor should know about this holiday beyond its name and date."""

        return next((str(text) for kind, text in _NOTES.items() if kind in self.holiday_types), "")


@dataclass(frozen=True, slots=True)
class CalendarContext:
    as_of: date
    today: tuple[PublicHolidayContextItem, ...]
    upcoming: tuple[PublicHolidayContextItem, ...]
    window_days: int
    region: str = ""

    @property
    def has_content(self) -> bool:
        return bool(self.today or self.upcoming)


def _continues(
    item: PublicHolidayContextItem, row: PublicHolidayObservation, taken: set[date]
) -> bool:
    """Whether this day belongs to the same time off, perhaps across a weekend."""

    if item.name != row.name:
        return False
    between = [
        item.last_day + timedelta(days=step) for step in range(1, (row.date - item.last_day).days)
    ]
    return all(day.weekday() >= _SATURDAY and day not in taken for day in between)


def _periods(rows: list[PublicHolidayObservation]) -> list[PublicHolidayContextItem]:
    taken = {row.date for row in rows}
    items: list[PublicHolidayContextItem] = []
    for row in rows:
        index = next(
            (i for i in range(len(items) - 1, -1, -1) if _continues(items[i], row, taken)), None
        )
        types = tuple(str(value) for value in row.holiday_types)
        if index is None:
            items.append(
                PublicHolidayContextItem(
                    date=row.date,
                    name=row.name,
                    holiday_types=types if row.national_holiday else (*types, REGIONAL),
                    source_name=row.source_name,
                    source_url=row.source_url,
                )
            )
            continue
        first = items[index]
        items[index] = PublicHolidayContextItem(
            date=first.date,
            name=first.name,
            # The day off in lieu needs no explanation once it is part of the period.
            holiday_types=tuple(
                dict.fromkeys(
                    kind for kind in (*first.holiday_types, *types) if kind != MARK_TYPES["in_lieu"]
                )
            ),
            source_name=first.source_name,
            source_url=first.source_url,
            end_date=row.date,
        )
    return items


def build_calendar_context(
    *,
    country: Country,
    as_of: date | None = None,
    window_days: int = 30,
    limit: int = 3,
    region: str = "",
) -> CalendarContext | None:
    """National holidays, and those of ``region`` when the exact place is known."""

    if not 1 <= window_days <= 90:
        raise ValueError("Holiday context window must be between 1 and 90 days.")
    if not 1 <= limit <= 6:
        raise ValueError("Holiday context limit must be between 1 and 6.")

    selected_date = as_of or timezone.localdate()
    end_date = selected_date + timedelta(days=window_days)
    rows = [
        row
        for row in PublicHolidayObservation.objects.filter(
            country=country,
            is_published=True,
            date__gte=selected_date,
            date__lte=end_date + _LONGEST_HOLIDAY,
        ).order_by("date", "name", "pk")
        if row.national_holiday or (region and region in row.subdivision_codes)
    ]
    items = [item for item in _periods(rows) if item.date <= end_date]
    context = CalendarContext(
        as_of=selected_date,
        today=tuple(item for item in items if item.date == selected_date)[:limit],
        upcoming=tuple(item for item in items if item.date > selected_date)[:limit],
        window_days=window_days,
        region=region,
    )
    return context if context.has_content else None
