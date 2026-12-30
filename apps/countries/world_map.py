"""The two sheets of the money atlas: outlines drawn once by ``scripts/build_world_map.py``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "world_map.json"


@dataclass(frozen=True, slots=True)
class MapSheet:
    name: str
    width: int
    height: int
    grid: str
    # Everything we have no money record for, as one outline.
    other: str
    places: tuple[tuple[str, str], ...]
    dots: tuple[tuple[str, int, int], ...]


@lru_cache(maxsize=1)
def map_sheets() -> tuple[MapSheet, ...]:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return tuple(
        MapSheet(
            name=name,
            width=sheet["width"],
            height=sheet["height"],
            grid=sheet["grid"],
            other=sheet["land"]["other"],
            places=tuple((code, path) for code, path in sheet["land"].items() if code != "other"),
            dots=tuple((code, x, y) for code, (x, y) in sheet["dots"].items()),
        )
        for name, sheet in ((name, data[name]) for name in ("world", "europe"))
    )
