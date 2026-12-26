"""The line of a past rate, drawn on the server for two widths. It needs no script to be read."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date

from django.utils.formats import date_format

from apps.culture.rates_through_time_chart import Scale, scale_of


@dataclass(frozen=True, slots=True)
class ChartSize:
    name: str
    width: int
    plot_height: int
    # The labels under the line that fit without touching each other.
    labels: int


CHART_SIZES = (ChartSize("wide", 640, 210, 7), ChartSize("narrow", 350, 170, 4))
_INSET = 14
_TOP = 20
_AXIS = 26


def _day_labels(first: date, last: date, room: int) -> list[tuple[date, str]]:
    """Round places on the axis: years, months or days, whichever fit."""

    months = (last.year - first.year) * 12 + last.month - first.month
    if months >= 18:
        years = last.year - first.year
        step = next(step for step in (1, 2, 5, 10, 20) if years / step <= room or step == 20)
        return [
            (date(year, 1, 1), str(year))
            for year in range(first.year, last.year + 1)
            if year % step == 0
        ]
    if months >= 2:
        step = 1 if months < room else 2 if months / 2 < room else 3
        found = []
        for index in range(0, months + 1, step):
            year, month = divmod(first.month - 1 + index, 12)
            day = date(first.year + year, month + 1, 1)
            found.append((day, date_format(day, "M")))
        return found
    days = (last - first).days
    step = 5 if days > 10 else 2
    return [
        (day, date_format(day, "j M"))
        for day in (date.fromordinal(one) for one in range(first.toordinal(), last.toordinal() + 1))
        if day.day == 1 or (day.day % step == 0 and day.day < 30)
    ]


def _scale(line: Sequence[tuple[date, float]]) -> Scale:
    """A few days differ by a fraction of a percent, so the scale fits the line and not zero."""

    values = [value for _day, value in line]
    lowest, highest = min(values), max(values)
    if highest > lowest * 2:
        return scale_of(values)
    room = max(highest - lowest, highest * 0.004)
    low, high = lowest - room * 0.18, highest + room * 0.12
    power = 10.0 ** math.floor(math.log10(high - low))
    step = next(power * unit for unit in (0.2, 0.5, 1, 2, 5) if (high - low) / (power * unit) <= 4)
    ticks = range(math.ceil(low / step), math.floor(high / step) + 1)
    return Scale(low, high, tuple(round(step * index, 12) for index in ticks), False)


def draw_line(
    line: Sequence[tuple[date, float]],
    *,
    marked: date | None,
    label: Callable[[float], str],
) -> tuple[dict[str, object], ...]:
    """The same line for two widths; ``label`` writes a value of the scale."""

    scale = _scale(line)
    return tuple(_draw(size, line, marked, scale, label) for size in CHART_SIZES)


def shares(line: Sequence[tuple[date, float]]) -> list[tuple[float, float]]:
    """Where each point stands in the plot, from 0 to 1: the script finds the nearest one."""

    scale = _scale(line)
    first, last = line[0][0].toordinal(), line[-1][0].toordinal()
    return [
        (
            round((day.toordinal() - first) / max(last - first, 1), 4),
            round(scale.share(value), 4),
        )
        for day, value in line
    ]


def _draw(size: ChartSize, line, marked, scale, label) -> dict[str, object]:
    first, last = line[0][0], line[-1][0]
    span = max((last - first).days, 1)
    ticks = [{"y": 0.0, "value": tick, "label": label(tick)} for tick in scale.ticks]
    # The scale has a column of its own, so its figures never lie on the line.
    left = _INSET + 7 * max((len(str(tick["label"])) for tick in ticks), default=0)
    width = size.width - _INSET - left
    baseline = _TOP + size.plot_height

    def x(day: date) -> float:
        return round(left + (day - first).days / span * width, 1)

    def y(value: float) -> float:
        return round(baseline - scale.share(value) * size.plot_height, 1)

    drawn = " ".join(f"{x(day)},{y(value)}" for day, value in line)
    # The mark stands on the last point before the chosen day, as the answer does.
    spot = next(((day, value) for day, value in reversed(line) if marked and day <= marked), None)
    return {
        "name": size.name,
        "width": size.width,
        "height": baseline + _AXIS,
        "left": left,
        "right": size.width - _INSET,
        "top": _TOP,
        "baseline": baseline,
        "axis_y": baseline + 18,
        "line": drawn,
        "area": f"{x(first)},{baseline} {drawn} {x(last)},{baseline}",
        "ticks": [tick | {"y": y(float(tick["value"]))} for tick in ticks],
        "days": [
            {"x": x(day), "label": text}
            for day, text in _day_labels(first, last, size.labels)
            if first <= day <= last and left + 10 <= x(day) <= size.width - 24
        ],
        "mark": {"x": x(spot[0]), "y": y(spot[1])} if spot else None,
        "log": scale.log,
    }
