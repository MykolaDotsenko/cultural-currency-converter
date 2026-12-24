"""Draw a share picture as JPEG, because messengers do not preview SVG and drop heavy files.

One engraved layout for every feature: a dark plate in the ink of a country, the rosette of its
currency, an optional photograph and a few lines of text. The caller supplies finished sentences;
nothing here calculates money.
"""

from __future__ import annotations

import bisect
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import lru_cache, partial
from io import BytesIO
from pathlib import Path
from typing import Any

from django.http import HttpResponse
from django.utils.translation import pgettext
from PIL import Image, ImageDraw, ImageFont, ImageOps

from apps.countries.engraving import VIEW_RADIUS, currency_engraving

WIDTH, HEIGHT = 1200, 630
_MARGIN = 72
# The proportions of A4, so a cover prints to the edge of the sheet.
POSTER_WIDTH, POSTER_HEIGHT = 1080, 1528
_POSTER_PHOTO_HEIGHT = 810
_POSTER_TITLE_SIZES = (170, 148, 126, 108, 92, 78, 66, 56)
_PHOTO_WIDTH = 440
# The house ink, for a card that belongs to no single country.
DEFAULT_INK = "#143028"
_PAPER = "#f7f1e3"
_GOLD = "#e2c88f"
_SOFT = "#dcd5c5"
_FONT_DIR = Path(__file__).resolve().parent / "fonts"
_FACES = {
    "display": (
        "newsreader-display-latin-core",
        "newsreader-display-latin-ext",
        "atlas-display-cyrillic",
    ),
    "text": (
        "inter-latin-wght-normal",
        "inter-latin-ext-wght-normal",
        "inter-cyrillic-wght-normal",
        "inter-greek-wght-normal",
        "noto-sans-tc-credits",
    ),
}
# A currency sign missing from the serif may still come from the sans.
_FALLBACKS = {"display": ("display", "text"), "text": ("text", "display")}
# Signs that no bundled face holds, written the way people also write them.
_SPELLED = {"\u0e3f": "THB\u00a0"}
_STEP = re.compile(r"-?\d+(?:\.\d+)?")


@dataclass(frozen=True, slots=True)
class SharePicture:
    kicker: str
    title: str
    figure: str
    lines: tuple[str, ...]
    footnote: str
    ink: str
    currency_code: str = ""
    photo: Path | None = None
    photo_caption: str = ""


@lru_cache(maxsize=128)
def _font(name: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(_FONT_DIR / f"{name}.woff2", size)
    font.set_variation_by_axes([weight])
    return font


@lru_cache(maxsize=2048)
def _drawable(name: str, character: str) -> bool:
    if character.isspace():
        return True
    font = _font(name, 24, 500)
    missing = font.getmask("\U0010fffe")
    glyph = font.getmask(character)
    return glyph.size != missing.size or bytes(glyph) != bytes(missing)


def _face_for(character: str, role: str) -> str | None:
    for candidate in _FALLBACKS[role]:
        for name in _FACES[candidate]:
            if _drawable(name, character):
                return name
    return None


def _spelled(text: str) -> str:
    for sign, words in _SPELLED.items():
        text = text.replace(sign, words)
    return text.replace("\u2248", pgettext("before a sum", "about") + "\u00a0")


def can_draw(text: str) -> bool:
    """Whether every letter has a glyph here. A picture must never show empty boxes."""

    return all(_face_for(character, "text") is not None for character in _spelled(text))


def _title_role(text: str) -> str:
    """The serif has no Cyrillic or Greek; such a title is set in the sans as a whole."""

    letters = [character for character in text if character.isalpha()]
    serif = all(any(_drawable(name, item) for name in _FACES["display"]) for item in letters)
    return "display" if serif else "text"


def _runs(text: str, role: str) -> list[tuple[str, str]]:
    runs: list[tuple[str, str]] = []
    for character in text:
        name = _face_for(character, role) or _FACES["text"][0]
        if runs and (runs[-1][0] == name or character.isspace()):
            runs[-1] = (runs[-1][0], runs[-1][1] + character)
        else:
            runs.append((name, character))
    return runs


def _length(text: str, role: str, size: int, weight: int) -> float:
    return sum(_font(name, size, weight).getlength(part) for name, part in _runs(text, role))


def _write(
    draw: ImageDraw.ImageDraw,
    at: tuple[float, float],
    text: str,
    *,
    role: str,
    size: int,
    weight: int,
    fill: str,
) -> None:
    x, baseline = at
    for name, part in _runs(text, role):
        font = _font(name, size, weight)
        draw.text((x, baseline), part, font=font, fill=fill, anchor="ls")
        x += font.getlength(part)


def _start_length(word: str, role: str, size: int, weight: int, end: int) -> float:
    return _length(word[:end], role, size, weight)


def _pieces(text: str, role: str, size: int, weight: int, width: float) -> Iterator[str]:
    """The words of a text, with any word wider than the column cut to fit it."""

    for word in text.split(" "):
        while _length(word, role, size, weight) > width:
            lengths = partial(_start_length, word, role, size, weight)
            fits = max(1, bisect.bisect_right(range(1, len(word)), width, key=lengths))
            yield word[:fits]
            word = word[fits:]
        yield word


def _wrap(text: str, role: str, size: int, weight: int, width: float, limit: int) -> list[str]:
    rows: list[str] = []
    for word in _pieces(text, role, size, weight, width):
        joined = f"{rows[-1]} {word}" if rows else word
        if rows and _length(joined, role, size, weight) <= width:
            rows[-1] = joined
        else:
            rows.append(word)
    if len(rows) <= limit:
        return rows
    kept = rows[:limit]
    while kept[-1] and _length(f"{kept[-1]}…", role, size, weight) > width:
        kept[-1] = kept[-1][:-1].rstrip()
    kept[-1] += "…"
    return kept


def _fitted(
    text: str, role: str, weight: int, width: float, sizes: tuple[int, ...], limit: int
) -> tuple[int, list[str]]:
    """The largest size at which the whole text fits, or the smallest with a clean cut."""

    for size in sizes:
        rows = _wrap(text, role, size, weight, width, limit)
        if not rows[-1].endswith("…") and all(
            _length(row, role, size, weight) <= width for row in rows
        ):
            return size, rows
    return sizes[-1], _wrap(text, role, sizes[-1], weight, width, limit)


def _curve(path: str) -> list[tuple[float, float]]:
    """Points along one engraved curve, written as ``M x y q cx cy dx dy … z``."""

    numbers = [float(value) for value in _STEP.findall(path)]
    x, y = numbers[0], numbers[1]
    points = [(x, y)]
    for index in range(2, len(numbers) - 3, 4):
        control_x, control_y, end_x, end_y = numbers[index : index + 4]
        for step in (0.25, 0.5, 0.75, 1.0):
            first, second = 2 * (1 - step) * step, step * step
            points.append(
                (x + first * control_x + second * end_x, y + first * control_y + second * end_y)
            )
        x, y = x + end_x, y + end_y
    return points


@lru_cache(maxsize=64)
def _rosette(code: str, radius: int) -> Image.Image:
    """The currency's own rosette as a mask, drawn large and reduced for clean lines."""

    scale = 2
    side = radius * 2 * scale
    mask = Image.new("L", (side, side), 0)
    draw = ImageDraw.Draw(mask)
    ratio = radius * scale / VIEW_RADIUS
    for ring in currency_engraving(code).rings:
        curve = _curve(ring.path)
        for angle in ring.angles:
            turn = math.radians(float(angle))
            cosine, sine = math.cos(turn) * ratio, math.sin(turn) * ratio
            draw.line(
                [
                    (side / 2 + x * cosine - y * sine, side / 2 + x * sine + y * cosine)
                    for x, y in curve
                ],
                fill=255,
                width=scale,
            )
    return mask.resize((radius * 2, radius * 2), Image.Resampling.LANCZOS)


def _paste_photo(canvas: Image.Image, card: SharePicture) -> None:
    if card.photo is None:
        return
    with Image.open(card.photo) as source:
        photo = ImageOps.fit(
            source.convert("RGB"), (_PHOTO_WIDTH, HEIGHT), Image.Resampling.LANCZOS
        )
    canvas.paste(photo, (WIDTH - _PHOTO_WIDTH, 0))
    if not card.photo_caption:
        return
    # The caption keeps its own dark band: a photograph is never shown without its real place.
    size, rows = _fitted(card.photo_caption, "text", 500, _PHOTO_WIDTH - 40, (18, 16), 2)
    band = 24 * len(rows) + 24
    shade = Image.new("L", (_PHOTO_WIDTH, band), 205)
    canvas.paste(card.ink, (WIDTH - _PHOTO_WIDTH, HEIGHT - band), shade)
    draw = ImageDraw.Draw(canvas)
    for index, row in enumerate(rows):
        _write(
            draw,
            (WIDTH - _PHOTO_WIDTH + 20, HEIGHT - band + 30 + 24 * index),
            row,
            role="text",
            size=size,
            weight=500,
            fill=_PAPER,
        )


_TITLE_SIZES = (50, 44, 38, 34, 30)
_FIGURE_SIZES = (104, 88, 74, 60, 48)
_LINE_SIZES = (25, 23, 21, 19, 18)


@dataclass(frozen=True, slots=True)
class _Row:
    text: str
    y: float
    role: str
    size: int
    weight: int
    fill: str


def _column(card: SharePicture, width: float, step: int) -> tuple[list[_Row], float, bool]:
    """Title, figure and lines from the top, how far down they reach and whether all of it fits."""

    placed: list[_Row] = []
    y, whole = 118.0, True

    def add(
        text: str, role: str, weight: int, sizes: tuple[int, ...], limit: int, **look: Any
    ) -> None:
        nonlocal y, whole
        size, rows = _fitted(text, role, weight, width, sizes, limit)
        whole = whole and not (rows[-1].endswith("\u2026") and not text.endswith("\u2026"))
        for row in rows:
            y += size * look["leading"]
            placed.append(_Row(row, y, role, size, weight, look["fill"]))

    add(card.title, _title_role(card.title), 450, _TITLE_SIZES[step:], 3, leading=1.14, fill=_PAPER)
    y += 14
    add(card.figure, "display", 460, _FIGURE_SIZES[step:], 1, leading=1.02, fill=_PAPER)
    y += 20
    for line in card.lines:
        add(line, "text", 500, _LINE_SIZES[step:], 2 + step, leading=1.42, fill=_SOFT)
        y += 6
    return placed, y, whole


def draw_landmark_picture(file: Path, caption: str) -> bytes:
    """One photograph at the size messengers expect, with its place and author."""

    with Image.open(file) as source:
        canvas = ImageOps.fit(source.convert("RGB"), (WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    canvas.paste(DEFAULT_INK, (0, HEIGHT - 52), Image.new("L", (WIDTH, 52), 205))
    size, rows = _fitted(caption, "text", 500, WIDTH - 80, (22, 19, 17), 1)
    _write(
        ImageDraw.Draw(canvas),
        (40, HEIGHT - 18),
        rows[0],
        role="text",
        size=size,
        weight=500,
        fill=_PAPER,
    )
    output = BytesIO()
    canvas.save(output, format="JPEG", quality=84, optimize=True)
    return output.getvalue()


def draw_share_picture(card: SharePicture) -> bytes:
    card = replace(
        card,
        title=_spelled(card.title),
        figure=_spelled(card.figure),
        lines=tuple(_spelled(line) for line in card.lines),
        footnote=_spelled(card.footnote),
    )
    canvas = Image.new("RGB", (WIDTH, HEIGHT), card.ink)
    if card.currency_code:
        radius = 300
        centre_x = WIDTH - _PHOTO_WIDTH if card.photo else 960
        lines = _rosette(card.currency_code, radius)
        strength = 0.2 if card.photo else 0.4
        canvas.paste(
            _GOLD,
            (centre_x - radius, HEIGHT // 2 - radius),
            lines.point([round(value * strength) for value in range(256)]),
        )
    _paste_photo(canvas, card)

    draw = ImageDraw.Draw(canvas)
    width = (WIDTH - _PHOTO_WIDTH if card.photo else 960) - _MARGIN - 40
    _write(
        draw,
        (_MARGIN, 96),
        card.kicker.upper(),
        role="text",
        size=20,
        weight=700,
        fill=_GOLD,
    )
    foot_size, foot_rows = _fitted(card.footnote, "text", 450, width, (18, 17, 16), 2)
    floor = HEIGHT - 48 - 25 * len(foot_rows)
    # Long words from a family still belong on the picture whole, so everything steps down together.
    for step in range(len(_TITLE_SIZES)):
        placed, bottom, whole = _column(card, width, step)
        if whole and bottom <= floor:
            break
    for row in placed:
        _write(
            draw,
            (_MARGIN, row.y),
            row.text,
            role=row.role,
            size=row.size,
            weight=row.weight,
            fill=row.fill,
        )
    for index, words in enumerate(reversed(foot_rows)):
        _write(
            draw,
            (_MARGIN, HEIGHT - 48 - index * 25),
            words,
            role="text",
            size=foot_size,
            weight=450,
            fill=_SOFT,
        )
    output = BytesIO()
    canvas.save(output, format="JPEG", quality=88, subsampling=0, optimize=True)
    return output.getvalue()


@dataclass(frozen=True, slots=True)
class CoverPoster:
    """A saved trip as one tall sheet: the whole photograph above an engraved plate."""

    kicker: str
    title: str
    lines: tuple[str, ...]
    ink: str
    currency_code: str
    photo: Path
    photo_caption: str
    figure: str = ""
    figure_note: str = ""


def draw_cover_poster(cover: CoverPoster) -> bytes:
    canvas = Image.new("RGB", (POSTER_WIDTH, POSTER_HEIGHT), cover.ink)
    # The rosette is an engraving on the plate, so the photograph covers its upper edge.
    lines = _rosette(cover.currency_code, 400)
    canvas.paste(
        _GOLD,
        (POSTER_WIDTH - 560, _POSTER_PHOTO_HEIGHT - 20),
        lines.point([round(value * 0.32) for value in range(256)]),
    )
    with Image.open(cover.photo) as source:
        photo = ImageOps.fit(
            source.convert("RGB"), (POSTER_WIDTH, _POSTER_PHOTO_HEIGHT), Image.Resampling.LANCZOS
        )
    canvas.paste(photo, (0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, _POSTER_PHOTO_HEIGHT, POSTER_WIDTH, _POSTER_PHOTO_HEIGHT + 5), fill=_GOLD)

    width = POSTER_WIDTH - 2 * _MARGIN
    y = _POSTER_PHOTO_HEIGHT + 92.0
    _write(
        draw,
        (_MARGIN, y),
        cover.kicker.upper(),
        role="text",
        size=28,
        weight=700,
        fill=_GOLD,
    )
    y += 14
    title = _spelled(cover.title)
    role = _title_role(title)
    # A short name alone on the plate may be large; next to a sum it leaves room for the sum.
    sizes, limit = ((108, 92, 78, 66, 56), 2) if cover.figure else (_POSTER_TITLE_SIZES, 3)
    size, rows = _fitted(title, role, 450, width, sizes, 1)
    if rows[0].endswith("\u2026") or size < 108:
        size, rows = _fitted(title, role, 450, width, sizes[-5:], limit)
    for row in rows:
        y += size * 1.08
        _write(draw, (_MARGIN, y), row, role=role, size=size, weight=450, fill=_PAPER)
    y += 26
    for line in cover.lines:
        y += 44
        _write(draw, (_MARGIN, y), line, role="text", size=32, weight=500, fill=_SOFT)
    if cover.figure:
        size, rows = _fitted(cover.figure, "display", 460, width, (92, 78, 64, 52), 1)
        y += 34 + size
        _write(draw, (_MARGIN, y), rows[0], role="display", size=size, weight=460, fill=_PAPER)
        if cover.figure_note:
            y += 48
            _write(
                draw,
                (_MARGIN, y),
                cover.figure_note,
                role="text",
                size=28,
                weight=500,
                fill=_SOFT,
            )
    credit_size, rows = _fitted(cover.photo_caption, "text", 450, width, (22, 20, 18), 1)
    for index, row in enumerate(("Cultural Currency Converter", *reversed(rows))):
        _write(
            draw,
            (_MARGIN, POSTER_HEIGHT - 52 - index * 28),
            row,
            role="text",
            size=credit_size,
            weight=450,
            fill=_SOFT,
        )
    output = BytesIO()
    canvas.save(output, format="JPEG", quality=90, subsampling=0, optimize=True)
    return output.getvalue()


@dataclass(frozen=True, slots=True)
class PlateLine:
    """What the sum buys there: the purchase and how many of it."""

    label: str
    count: str


@dataclass(frozen=True, slots=True)
class PlacePlate:
    """One place on a comparison: its photograph above a plate in its own ink."""

    name: str
    figure: str
    lines: tuple[PlateLine, ...]
    ink: str
    currency_code: str
    photo: Path | None = None
    photo_caption: str = ""


@dataclass(frozen=True, slots=True)
class PlacesPicture:
    title: str
    places: tuple[PlacePlate, ...]
    footnote: str


_PLACES_PHOTO_HEIGHT = 240
_PLACES_TITLE_HEIGHT = 98
_PLACES_FOOT_HEIGHT = 50


def _fitted_plates(
    texts: list[str], role: str, weight: int, width: float, sizes: tuple[int, ...], limit: int
) -> tuple[int, list[list[str]]]:
    """One size for the same line of every plate, so no place looks more important."""

    size = min(_fitted(text, role, weight, width, sizes, limit)[0] for text in texts)
    return size, [_wrap(text, role, size, weight, width, limit) for text in texts]


def draw_places_picture(card: PlacesPicture) -> bytes:
    """The same sum in two to four places, side by side and of equal size."""

    canvas = Image.new("RGB", (WIDTH, HEIGHT), DEFAULT_INK)
    count = len(card.places)
    column = WIDTH // count
    pad = 40 if count == 2 else 26
    width = column - 2 * pad
    plate_top = _PLACES_PHOTO_HEIGHT + _PLACES_TITLE_HEIGHT
    plate_height = HEIGHT - plate_top - _PLACES_FOOT_HEIGHT
    for index, place in enumerate(card.places):
        left = index * column
        plate = Image.new("RGB", (column, plate_height), place.ink)
        radius = 190
        plate.paste(
            _GOLD,
            (column - radius - 20, plate_height // 2 - radius),
            _rosette(place.currency_code, radius).point(
                [round(value * 0.22) for value in range(256)]
            ),
        )
        canvas.paste(plate, (left, plate_top))
        if place.photo is not None:
            with Image.open(place.photo) as source:
                photo = ImageOps.fit(
                    source.convert("RGB"),
                    (column, _PLACES_PHOTO_HEIGHT),
                    Image.Resampling.LANCZOS,
                    # A wide strip keeps the top of a tower and drops the ground.
                    centering=(0.5, 0.3),
                )
            canvas.paste(photo, (left, 0))

    draw = ImageDraw.Draw(canvas)
    if captions := [place.photo_caption for place in card.places if place.photo_caption]:
        size, rows = _fitted_plates(captions, "text", 500, width, (17, 16, 15, 14), 2)
        band = 21 * max(len(lines) for lines in rows) + 16
        shade = Image.new("L", (WIDTH, band), 205)
        canvas.paste(DEFAULT_INK, (0, _PLACES_PHOTO_HEIGHT - band), shade)
        for index, place in enumerate(card.places):
            if not place.photo_caption:
                continue
            for step, row in enumerate(_wrap(place.photo_caption, "text", size, 500, width, 2)):
                spot = (index * column + pad, _PLACES_PHOTO_HEIGHT - band + 23 + 21 * step)
                _write(draw, spot, row, role="text", size=size, weight=500, fill=_PAPER)

    title = _spelled(card.title)
    role = _title_role(title)
    title_size, title_rows = _fitted(title, role, 450, WIDTH - 80, (62, 56, 50, 45, 40), 1)
    if title_rows[0].endswith("\u2026"):
        title_size, title_rows = _fitted(title, role, 450, WIDTH - 80, (40, 36, 32), 2)
    y = _PLACES_PHOTO_HEIGHT + (_PLACES_TITLE_HEIGHT - title_size * 1.1 * len(title_rows)) / 2
    for text in title_rows:
        y += title_size * 1.1
        at = (40, y - title_size * 0.24)
        _write(draw, at, text, role=role, size=title_size, weight=450, fill=_PAPER)

    name_size, names = _fitted_plates(
        [place.name for place in card.places], "text", 650, width, (28, 26, 24, 22, 20), 1
    )
    figure_size, figures = _fitted_plates(
        [_spelled(place.figure) for place in card.places],
        "display",
        460,
        width,
        (72, 66, 60, 52, 46, 40, 34, 28),
        1,
    )
    # A narrow plate stacks the purchase over its count instead of making both too small to read.
    stacked = count > 2
    shown = [
        [
            (line.label, line.count) if stacked else (f"{line.label}: {line.count}",)
            for line in place.lines
        ]
        for place in card.places
    ]
    last = [_spelled(rows[-1]) for lines in shown for rows in lines]
    line_size = (
        _fitted_plates(last, "text", 500, width, (30, 28, 26, 24, 22, 20), 1)[0] if last else 0
    )
    for index in range(count):
        left = index * column + pad
        y = plate_top + 44.0
        _write(
            draw, (left, y), names[index][0], role="text", size=name_size, weight=650, fill=_GOLD
        )
        y += 16 + figure_size * 0.86
        _write(
            draw,
            (left, y),
            figures[index][0],
            role="display",
            size=figure_size,
            weight=460,
            fill=_PAPER,
        )
        y += 14
        for words in shown[index]:
            if stacked:
                y += 27
                _write(draw, (left, y), words[0], role="text", size=20, weight=500, fill=_SOFT)
            y += line_size * (1.1 if stacked else 1.3)
            row = _wrap(_spelled(words[-1]), "text", line_size, 500, width, 1)[0]
            _write(draw, (left, y), row, role="text", size=line_size, weight=500, fill=_PAPER)
    for index in range(1, count):
        draw.line((index * column, 0, index * column, _PLACES_PHOTO_HEIGHT), fill=_GOLD, width=2)
        draw.line(
            (index * column, plate_top, index * column, HEIGHT - _PLACES_FOOT_HEIGHT), _GOLD, 2
        )
    for edge in (_PLACES_PHOTO_HEIGHT, HEIGHT - _PLACES_FOOT_HEIGHT):
        draw.line((0, edge, WIDTH, edge), fill=_GOLD, width=2)

    brand = "Cultural Currency Converter"
    room = WIDTH - 80 - _length(brand, "text", 20, 650) - 40
    foot_size, foot = _fitted(_spelled(card.footnote), "text", 450, room, (20, 19, 18, 17), 1)
    base = HEIGHT - 19
    _write(draw, (40, base), foot[0], role="text", size=foot_size, weight=450, fill=_SOFT)
    end = WIDTH - 40 - _length(brand, "text", 20, 650)
    _write(draw, (end, base), brand, role="text", size=20, weight=650, fill=_GOLD)
    output = BytesIO()
    canvas.save(output, format="JPEG", quality=88, subsampling=0, optimize=True)
    return output.getvalue()


def picture_response(body: bytes, name: str, *, private: bool = False) -> HttpResponse:
    response = HttpResponse(body, content_type="image/jpeg")
    response["Content-Disposition"] = f'inline; filename="{name}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["X-Robots-Tag"] = "noindex"
    response["Cache-Control"] = "private, no-store" if private else "public, max-age=3600"
    return response
