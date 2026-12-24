"""Server-rendered geometry for the time machine's price line. No script is needed to read it."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from apps.common.data_text import local_text
from apps.common.number_text import group_thousands
from apps.culture.money_history import load_money_history
from apps.culture.time_machine import TimeTrip

_CHARACTER_WIDTH = 6.4


@dataclass(frozen=True, slots=True)
class ChartSize:
    name: str
    width: int
    height: int
    left: int
    year_step: int
    interactive: bool


CHART_SIZES = (
    ChartSize("wide", 1120, 330, 60, 10, True),
    ChartSize("medium", 680, 280, 56, 10, False),
    ChartSize("compact", 330, 220, 46, 20, False),
)
_TOP = 26
_RIGHT = 14
_BAND_HEIGHT = 20
_AXIS_HEIGHT = 48


def _axis_step(highest: float) -> float:
    """The smallest round step (1, 2 or 5 times a power of ten) that needs at most five lines."""

    power = 10.0 ** (math.floor(math.log10(highest)) - 1)
    return next(power * unit for unit in (1, 2, 5, 10, 20, 50) if highest / (power * unit) <= 5)


def _axis_label(value: float) -> str:
    return group_thousands(f"{value:.2f}".rstrip("0").rstrip(".") if value < 10 else f"{value:.0f}")


def build_price_line(trip: TimeTrip) -> tuple[dict[str, object], ...]:
    history = load_money_history()
    index = history.price_index[trip.country.iso2]
    latest = index[trip.today_year]
    values = {year: float(trip.amount_now * index[year] / latest) for year in sorted(index)}
    return tuple(_chart(trip, values, size) for size in CHART_SIZES)


def _chart(trip: TimeTrip, values: dict[int, float], size: ChartSize) -> dict[str, object]:
    first, last = min(values), max(values)
    highest = max(values.values()) * 1.04
    plot_width = size.width - size.left - _RIGHT
    baseline = size.height - _AXIS_HEIGHT
    plot_height = baseline - _TOP

    def x(year: float) -> float:
        return round(size.left + (year - first) / (last - first) * plot_width, 1)

    def y(value: float) -> float:
        return round(baseline - value / highest * plot_height, 1)

    line = " ".join(f"{x(year)},{y(value)}" for year, value in values.items())
    step = _axis_step(highest)
    ticks = []
    tick = 0.0
    while tick <= highest:
        ticks.append({"y": y(tick), "label": _axis_label(tick)})
        tick += step
    bands = []
    # A pound that changed only its parts is still one band.
    distinct = len({era.name for era in trip.country.eras}) > 1
    for era in trip.country.eras if distinct else ():
        start = x(max(era.first_year, first))
        end = x(min(era.last_year + 1 if era.last_year else last, last))
        width = round(end - start - 2, 1)
        name = local_text(era.name)
        label = name if len(name) * _CHARACTER_WIDTH + 8 <= width else ""
        bands.append(
            {
                "x": start,
                "width": max(width, 1),
                "middle": round(start + width / 2, 1),
                "label": label,
            }
        )
    slot = plot_width / (last - first)
    marker_x = x(trip.year)
    return {
        "name": size.name,
        "width": size.width,
        "height": size.height,
        "left": size.left,
        "right": size.width - _RIGHT,
        "top": _TOP,
        "baseline": baseline,
        "axis_y": baseline + 18,
        "band_y": baseline + 26,
        "band_text_y": baseline + 40,
        "line": line,
        "area": f"{x(first)},{baseline} {line} {x(last)},{baseline}",
        "ticks": ticks,
        "years": [
            {"x": x(year), "label": year}
            for year in range(first - first % 10, last + 1, size.year_step)
            if year >= first and x(last) - x(year) > 12
        ],
        "bands": bands,
        "marker": {
            "x": marker_x,
            "y": y(values[trip.year]),
            "anchor": "start" if marker_x < size.width / 2 else "end",
            "text_x": round(marker_x + (8 if marker_x < size.width / 2 else -8), 1),
        },
        "end": {"x": x(last), "y": y(values[last])},
        "slots": [
            {
                "year": year,
                "x": round(x(year) - slot / 2, 1),
                "width": round(slot, 2),
                "cx": x(year),
                "cy": y(values[year]),
            }
            for year in values
            if year != last
        ]
        if size.interactive
        else [],
        "height_plot": baseline - _TOP,
    }


def decade_stops(trip: TimeTrip) -> list[int]:
    first, last = load_money_history().years(trip.country.iso2)
    return [year for year in range(first - first % 10, last, 10) if year >= first]


def amount_in_year(trip: TimeTrip, year: int) -> Decimal:
    """What the same shopping cost in another year, in the money used then."""

    index = load_money_history().price_index[trip.country.iso2]
    era = trip.country.era(year)
    return trip.amount_now * index[year] / index[trip.today_year] * era.units_per_current
