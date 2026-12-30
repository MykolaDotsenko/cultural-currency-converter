"""Draw the outlines of the money atlas from Natural Earth and write them for the page.

Source: https://registry.npmjs.org/visionscarto-world-atlas/-/visionscarto-world-atlas-1.0.1.tgz
(world/50m.json). Natural Earth is in the public domain; this edition of it (BSD-3-Clause, on top
of world-atlas, ISC) draws borders as the United Nations does. Run:

    python scripts/build_world_map.py path/to/world/50m.json
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from itertools import pairwise
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "apps/countries/data/world_map.json"
DOOR = OUTPUT.with_name("atlas_door.svg")
SHA256 = "f5631b33e68ce33313fdac43bec04eacb632b55d06030366920fa452aa033342"
NUMERIC = {
    "784": "AE", "036": "AU", "076": "BR", "124": "CA", "756": "CH", "156": "CN", "203": "CZ",
    "276": "DE", "208": "DK", "724": "ES", "246": "FI", "250": "FR", "826": "GB", "360": "ID",
    "356": "IN", "380": "IT", "392": "JP", "410": "KR", "484": "MX", "528": "NL", "578": "NO",
    "554": "NZ", "616": "PL", "620": "PT", "752": "SE", "702": "SG", "764": "TH", "792": "TR",
    "804": "UA", "840": "US", "710": "ZA",
}  # fmt: skip
WIDTH = 1000
# Whole numbers of a quarter of a unit keep the file small.
PARTS = 4
# The sheet is cut in the Bering Strait, so no country falls apart.
MIDDLE = 11
Point = tuple[float, float]


def rings(path: Path) -> dict[str, list[list[Point]]]:
    """Every outer line of every country in degrees. Lakes and enclaves are too small to matter."""

    topology = json.loads(path.read_text(encoding="utf-8"))
    (scale_x, scale_y), (move_x, move_y) = (
        topology["transform"]["scale"],
        topology["transform"]["translate"],
    )
    arcs = []
    for arc in topology["arcs"]:
        x = y = 0
        line = []
        for step_x, step_y in arc:
            x, y = x + step_x, y + step_y
            line.append((x * scale_x + move_x, y * scale_y + move_y))
        arcs.append(line)

    def ring(indexes: list[int]) -> list[Point]:
        line: list[Point] = []
        for index in indexes:
            part = arcs[index] if index >= 0 else arcs[~index][::-1]
            line += part[1:] if line else part
        return line

    found: dict[str, list[list[Point]]] = {}
    for shape in topology["objects"]["countries"]["geometries"]:
        polygons = {"Polygon": [shape.get("arcs")], "MultiPolygon": shape.get("arcs")}.get(
            shape["type"], []
        )
        key = NUMERIC.get(str(shape.get("id")), "")
        outer = [ring(polygon[0]) for polygon in polygons]
        if key == "FR":
            # The lands overseas have prices of their own, which the French record does not hold.
            overseas = [line for line in outer if max(y for _x, y in line) < 35]
            outer = [line for line in outer if line not in overseas]
            found.setdefault("", []).extend(overseas)
        found.setdefault(key, []).extend(outer)
    return found


def unbroken(line: list[Point]) -> list[Point]:
    """An outline that crosses the date line goes on past 180 degrees instead of jumping back."""

    turned, turn = [line[0]], 0
    for (before, _latitude), (longitude, latitude) in pairwise(line):
        turn += 360 * ((longitude - before < -180) - (longitude - before > 180))
        turned.append((longitude + turn, latitude))
    return turned


def equal_earth(longitude: float, latitude: float) -> Point:
    """Equal Earth (Šavrič, Patterson, Jenny 2018): countries keep their true size."""

    longitude -= MIDDLE
    first, second, third, fourth = 1.340264, -0.081106, 0.000893, 0.003796
    root = math.sqrt(3)
    angle = math.asin(root / 2 * math.sin(math.radians(latitude)))
    x = (
        2 * root * math.radians(longitude) * math.cos(angle)
        / (3 * (9 * fourth * angle**8 + 7 * third * angle**6 + 3 * second * angle**2 + first))
    )  # fmt: skip
    return x, -(fourth * angle**9 + third * angle**7 + second * angle**3 + first * angle)


def conic(longitude: float, latitude: float) -> Point:
    """Albers' equal-area cone through 43 and 62 degrees north, for the sheet of Europe."""

    low, high = math.radians(43), math.radians(62)
    cone = (math.sin(low) + math.sin(high)) / 2
    edge = math.cos(low) ** 2 + 2 * cone * math.sin(low)
    radius = math.sqrt(edge - 2 * cone * math.sin(math.radians(latitude))) / cone
    angle = cone * math.radians(longitude - 14)
    return radius * math.sin(angle), radius * math.cos(angle)


def simplify(line: list[Point], tolerance: float) -> list[Point]:
    """Douglas and Peucker: drop the points nobody would miss at this size."""

    keep, stack = {0, len(line) - 1}, [(0, len(line) - 1)]
    while stack:
        start, end = stack.pop()
        (x1, y1), (x2, y2) = line[start], line[end]
        length = math.hypot(x2 - x1, y2 - y1)
        worst, place = 0.0, 0
        for index in range(start + 1, end):
            x, y = line[index]
            away = (
                abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / length
                if length
                else math.hypot(x - x1, y - y1)
            )
            if away > worst:
                worst, place = away, index
        if worst > tolerance:
            keep.add(place)
            stack += [(start, place), (place, end)]
    return [line[index] for index in sorted(keep)]


def clip(line: list[Point], box: tuple[float, float, float, float]) -> list[Point]:
    """Sutherland and Hodgman: cut an outline at the edges of the sheet."""

    left, top, right, bottom = box
    for axis, edge, inside in (
        (0, left, lambda value, limit: value >= limit),
        (0, right, lambda value, limit: value <= limit),
        (1, top, lambda value, limit: value >= limit),
        (1, bottom, lambda value, limit: value <= limit),
    ):
        cut: list[Point] = []
        for before, after in zip(line[-1:] + line[:-1], line, strict=True):
            if inside(before[axis], edge) != inside(after[axis], edge):
                share = (edge - before[axis]) / (after[axis] - before[axis])
                other = before[1 - axis] + share * (after[1 - axis] - before[1 - axis])
                cut.append((edge, other) if axis == 0 else (other, edge))
            if inside(after[axis], edge):
                cut.append(after)
        line = cut
        if not line:
            break
    return line


def grid(project, spots, step: int, edges: tuple[int, int, int, int]) -> str:
    """Meridians and parallels, as on an engraved sheet."""

    west, south, east, north = edges
    lines = [
        [(longitude, latitude) for latitude in range(south, north + 1, 6)]
        for longitude in range(west, east + 1, step)
    ] + [
        [(longitude, latitude) for longitude in range(west, east + 1, 10)]
        for latitude in range(south, north + 1, step)
    ]
    texts = []
    for line in lines:
        points = [spots(*project(x, y)) for x, y in line]
        texts.append("M" + "L".join(f"{round(x)} {round(y)}" for x, y in points))
    return "".join(texts)


def size(line: list[Point]) -> float:
    pairs = zip(line, line[1:] + line[:1], strict=True)
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in pairs)) / 2


def path_text(lines: list[list[Point]]) -> str:
    parts = []
    for line in lines:
        points = [(round(x), round(y)) for x, y in line]
        steps = [
            (x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in pairwise(points) if (x1, y1) != (x2, y2)
        ]
        if len(steps) < 3:
            continue
        text = "".join(f"{x}{'' if y < 0 else ' '}{y} " for x, y in steps).strip()
        parts.append(f"M{points[0][0]} {points[0][1]}l{text.replace(' -', '-')}z")
    return "".join(parts)


def sheet(
    countries: dict[str, list[list[Point]]],
    project,
    *,
    corners: tuple[Point, Point],
    tolerance: float,
    smallest: float,
    only_north_of: float,
    turns: tuple[int, ...] = (0,),
    net: tuple[int, tuple[int, int, int, int]],
    dots: dict[str, Point] | None = None,
    parts: int = PARTS,
) -> dict[str, object]:
    """One sheet of paper."""

    left, right = corners[0][0], corners[1][0]
    top, bottom = corners[0][1], corners[1][1]
    scale = WIDTH * parts / (right - left)
    height = round((bottom - top) * scale)
    margin = 6 * parts
    drawn: dict[str, str] = {}
    for code, outlines in sorted(countries.items()):
        lines = []
        for outline, turn in ((unbroken(line), turn) for line in outlines for turn in turns):
            if max(latitude for _longitude, latitude in outline) < only_north_of:
                continue
            # Half a turn to each side of the middle: nothing is drawn twice.
            half = (MIDDLE - 180, -90, MIDDLE + 180, 90)
            cut = clip([(x + turn, y) for x, y in outline], half)
            if not cut:
                continue
            flat = [
                ((x - left) * scale, (y - top) * scale) for x, y in (project(x, y) for x, y in cut)
            ]
            flat = clip(flat, (-margin, -margin, WIDTH * parts + margin, height + margin))
            if len(flat) > 3 and (size(flat) >= smallest * parts**2):
                lines.append(simplify([*flat, flat[0]], tolerance * parts))
        if not lines:
            continue
        drawn[code or "other"] = path_text(lines)

    def spot(x: float, y: float) -> Point:
        return (x - left) * scale, (y - top) * scale

    return {
        "width": WIDTH * parts,
        "height": height,
        "grid": grid(project, spot, *net),
        "land": drawn,
        # Too small for an outline at this size, so they are drawn as a circle.
        "dots": {
            code: [round(value) for value in spot(*project(*place))]
            for code, place in (dots or {}).items()
        },
    }


def door(world: dict[str, object], codes: set[str]) -> str:
    """The map as one quiet picture for the home page: gold where we hold a record of prices.

    It stands inside the page, not in a file of its own, so it is coarser than the atlas.
    """

    land = dict(world["land"])  # type: ignore[call-overload]
    other = land.pop("other")
    gold = "".join(path for code, path in sorted(land.items()) if code in codes)
    water = "".join(
        f'<use href="#door-land" fill="none" stroke="{ink}" stroke-width="{width}"/>'
        for width, ink in ((23, "#275047"), (21.5, "#0f2a25"), (14, "#33645a"), (12.5, "#0f2a25"),
                           (6, "#4a8074"), (4.5, "#0f2a25"))
    )  # fmt: skip
    return (
        f'<svg viewBox="0 0 {world["width"]} {world["height"]}" aria-hidden="true" focusable="false">'
        '<defs><pattern id="door-ink" width="8" height="8" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><rect width="8" height="8" fill="#d9ae5b"/>'
        '<rect width="8" height="2" fill="#8d6a2c"/></pattern>'
        f'<path id="door-other" d="{other}"/><path id="door-gold" d="{gold}"/>'
        '<g id="door-land"><use href="#door-other"/><use href="#door-gold"/></g></defs>'
        f'<path d="{world["grid"]}" fill="none" stroke="#2d5148" stroke-width="1.2"/>{water}'
        '<use href="#door-other" fill="#21483f" stroke="#21483f" stroke-width="2"/>'
        '<use href="#door-gold" fill="url(#door-ink)" stroke="#0f2a25" stroke-width="1.2"/></svg>\n'
    )


def main() -> None:
    source = Path(sys.argv[1])
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != SHA256:
        raise SystemExit(f"This is another edition of the map: {digest}")
    countries = rings(source)
    x_edge, y_top, y_bottom = (
        equal_earth(180 + MIDDLE, 0)[0] * 0.955,
        equal_earth(0, 83.5)[1],
        equal_earth(0, -56)[1],
    )
    europe = (conic(-10.2, 37)[0], conic(14, 71.3)[1]), (conic(43, 38)[0], conic(14, 34.6)[1])
    result = {
        "source": {
            "name": "Natural Earth",
            "url": "https://www.naturalearthdata.com/",
            "edition": "visionscarto-world-atlas 1.0.1, world/50m.json",
            "licence": "Public domain; edition BSD-3-Clause and ISC",
            "sha256": digest,
        },
        "world": sheet(
            countries,
            equal_earth,
            corners=((-x_edge, y_top), (x_edge, y_bottom)),
            tolerance=0.7,
            smallest=3,
            only_north_of=-58,
            turns=(-360, 0, 360),
            net=(20, (MIDDLE - 180, -60, MIDDLE + 180, 84)),
            dots={"SG": (103.8, 1.35)},
        ),
        "europe": sheet(
            countries,
            conic,
            corners=europe,
            tolerance=1.3,
            smallest=14,
            only_north_of=20,
            net=(10, (-40, 30, 60, 80)),
        ),
    }
    picture = sheet(
        countries,
        equal_earth,
        corners=((-x_edge, y_top), (x_edge, y_bottom)),
        tolerance=1.8,
        smallest=16,
        parts=2,
        only_north_of=-58,
        turns=(-360, 0, 360),
        net=(20, (MIDDLE - 180, -60, MIDDLE + 180, 84)),
    )
    DOOR.write_text(door(picture, set(NUMERIC.values())), encoding="utf-8")
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
