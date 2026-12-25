"""Server-rendered geometry for the line of yearly rates. No script is needed to read it.

The plot keeps the same margin on both sides as the thumb of a range input, so the slider under the
line points at the year above it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from apps.common.data_text import local_text
from apps.culture.money_history import MoneyCountry
from apps.culture.rate_history import Years
from apps.culture.rates_through_time import VIEW_PLACES, RateStory

_CHARACTER_WIDTH = 6.6
_INSET = 14
_TOP = 22
_AXIS = 22
_BAND = 20
_BAND_GAP = 4
# Above this spread an even scale would flatten the early years to a line on the floor.
_LOG_FROM = 40


@dataclass(frozen=True, slots=True)
class ChartSize:
    name: str
    width: int
    plot_height: int


CHART_SIZES = (
    ChartSize("wide", 1060, 220),
    ChartSize("medium", 640, 190),
    ChartSize("compact", 330, 150),
)


@dataclass(frozen=True, slots=True)
class Scale:
    low: float
    high: float
    ticks: tuple[float, ...]
    log: bool

    def share(self, value: float) -> float:
        """How high a value stands, from 0 at the bottom to 1 at the top."""

        if self.log:
            return math.log(value / self.low) / math.log(self.high / self.low)
        return (value - self.low) / (self.high - self.low)


def _scale(values: list[float]) -> Scale:
    lowest, highest = min(values), max(values)
    if highest / lowest >= _LOG_FROM:
        first, last = math.floor(math.log10(lowest)), math.ceil(math.log10(highest))
        step = max(1, math.ceil((last - first) / 4))
        # Whole powers only, and none on the very edge, where its label would be cut.
        ticks = tuple(10.0**power for power in range(first, last, step))
        return Scale(10.0**first, 10.0**last, ticks, True)
    # A line that hardly moves should look so; a line that halves should not touch the floor.
    low = 0.0 if lowest < highest * 0.45 else lowest - (highest - lowest) * 0.35
    if highest - lowest < highest * 0.02:
        low = highest * 0.9
    high = highest + (highest - low) * 0.12
    power = 10.0 ** math.floor(math.log10(high - low))
    step = next(power * unit for unit in (0.2, 0.5, 1, 2, 5) if (high - low) / (power * unit) <= 4)
    first = math.ceil(low / step) if low else 1
    ticks = tuple(round(step * index, 10) for index in range(first, math.floor(high / step) + 1))
    return Scale(low, high, ticks, False)


def _bands(
    country: MoneyCountry, years: Years, x: Callable[[int], float]
) -> list[dict[str, object]]:
    """What people paid with, when that changed inside the line."""

    eras = [
        era
        for era in country.eras
        if era.first_year <= years.last and (era.last_year or years.last) >= years.first
    ]
    if len({era.name for era in eras}) < 2:
        return []
    bands = []
    for era in eras:
        start = x(max(era.first_year, years.first))
        end = x(min(era.last_year + 1 if era.last_year else years.last, years.last))
        width = max(round(end - start - 2, 1), 1)
        name = local_text(era.plural)
        bands.append(
            {
                "x": start,
                "width": width,
                "middle": round(start + width / 2, 1),
                "label": name if len(name) * _CHARACTER_WIDTH + 8 <= width else "",
            }
        )
    return bands


def build_rate_line(
    story: RateStory, *, label: Callable[[float], str]
) -> tuple[dict[str, object], ...]:
    """The same line for three widths. ``label`` writes a value of the scale."""

    values = {year: float(value) for year, value in sorted(story.line.items())}
    years = Years(min(values), max(values))
    scale = _scale(list(values.values()))
    marked = [story.year] if story.view == VIEW_PLACES else [story.year, story.later]
    return tuple(_chart(story, size, values, years, scale, marked, label) for size in CHART_SIZES)


def spark_line(line: Mapping[int, Decimal]) -> str:
    """The bare line in a box of 300 by 56, to be stretched to any width."""

    values = {year: float(value) for year, value in sorted(line.items())}
    years = Years(min(values), max(values))
    scale = _scale(list(values.values()))
    return " ".join(
        f"{round((year - years.first) / (years.last - years.first) * 300, 1)},"
        f"{round(54 - scale.share(value) * 52, 1)}"
        for year, value in values.items()
    )


def _year_labels(size: ChartSize, years: Years, x: Callable[[int], float]) -> list[int]:
    """Round years, as many as fit without touching each other."""

    per_year = (size.width - 2 * _INSET) / (years.last - years.first)
    step = next(step for step in (5, 10, 20) if step * per_year >= 46 or step == 20)
    return [
        year
        for year in range(years.first - years.first % step, years.last + 1, step)
        if year >= years.first and x(year) > _INSET + 12 and x(years.last) - x(year) > 12
    ]


def _chart(
    story: RateStory,
    size: ChartSize,
    values: dict[int, float],
    years: Years,
    scale: Scale,
    marked: list[int],
    label: Callable[[float], str],
) -> dict[str, object]:
    width = size.width - 2 * _INSET
    baseline = _TOP + size.plot_height

    def x(year: int) -> float:
        return round(_INSET + (year - years.first) / (years.last - years.first) * width, 1)

    def y(value: float) -> float:
        return round(baseline - scale.share(value) * size.plot_height, 1)

    line = " ".join(f"{x(year)},{y(value)}" for year, value in values.items())
    rows = [bands for country in (story.home, story.there) if (bands := _bands(country, years, x))]
    band_top = baseline + _AXIS + 4
    return {
        "name": size.name,
        "width": size.width,
        "height": band_top + len(rows) * (_BAND + _BAND_GAP),
        "left": _INSET,
        "right": size.width - _INSET,
        "top": _TOP,
        "baseline": baseline,
        "axis_y": baseline + 17,
        "line": line,
        "area": f"{x(years.first)},{baseline} {line} {x(years.last)},{baseline}",
        "ticks": [{"y": y(tick), "label": label(tick)} for tick in scale.ticks],
        "years": [{"x": x(year), "label": year} for year in _year_labels(size, years, x)],
        "bands": [
            {
                "y": band_top + index * (_BAND + _BAND_GAP),
                "text_y": band_top + index * (_BAND + _BAND_GAP) + 14,
                "parts": bands,
            }
            for index, bands in enumerate(rows)
        ],
        "marks": [
            {"name": name, "x": x(year), "y": y(values[year])}
            for name, year in zip(("year", "later"), marked, strict=False)
            if year in values
        ],
        "log": scale.log,
    }
