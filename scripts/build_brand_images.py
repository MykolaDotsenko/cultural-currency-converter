"""Draw the app icons, the tab icon and the picture of a shared link from the one brand mark.

Run after changing ``templates/components/icons/brand_mark.html`` or the slogan::

    python scripts/build_brand_images.py
"""

from __future__ import annotations

import math
import sys
from itertools import pairwise
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apps.countries.share_picture import (  # noqa: E402
    HEIGHT,
    WIDTH,
    _length,
    _write,
)

INK, PAPER, GOLD = "#173f36", "#f7f1e3", "#e2c88f"
SCALE = 4
# The mark fills this share of the tile, so a round launcher mask never cuts it.
MARK_SHARE = 0.68
# A tab shows sixteen pixels: the mark is larger there and the corners are cut by us.
TAB_ICON = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="{INK}"/>
  <g transform="translate(7 6) scale(.78)" fill="none" stroke-linecap="round" stroke-linejoin="round">
    <path stroke="{PAPER}" stroke-width="6" d="M48.9 12.9A22 22 0 1 0 48.9 41.1"/>
    <path stroke="{GOLD}" stroke-width="5" d="M32 14V27H50M8 59Q32 50 56 59"/>
  </g>
</svg>
"""


def _stroke(draw: ImageDraw.ImageDraw, points: list[tuple[float, float]], width: float, ink: str):
    """Discs along the line give round ends and joins that Pillow lines do not have."""

    radius = width / 2
    for (x1, y1), (x2, y2) in pairwise(points):
        steps = max(1, int(math.dist((x1, y1), (x2, y2)) * 2))
        for step in range(steps + 1):
            x, y = x1 + (x2 - x1) * step / steps, y1 + (y2 - y1) * step / steps
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=ink)


def draw_mark(size: int, *, ring: str = PAPER, accent: str = GOLD) -> Image.Image:
    """The mark alone on a transparent square."""

    side = size * SCALE
    unit = side / 64
    image = Image.new("RGBA", (side, side))
    draw = ImageDraw.Draw(image)

    def at(x: float, y: float) -> tuple[float, float]:
        return x * unit, y * unit

    ring_points = [
        at(32 + 22 * math.cos(math.radians(turn)), 27 + 22 * math.sin(math.radians(turn)))
        for turn in range(40, 321, 2)
    ]
    bridge = [
        at((1 - t) ** 2 * 8 + 2 * (1 - t) * t * 32 + t**2 * 56, 59 - 18 * (1 - t) * t)
        for t in (step / 40 for step in range(41))
    ]
    _stroke(draw, ring_points, 5 * unit, ring)
    _stroke(draw, [at(32, 14), at(32, 27), at(50, 27)], 4 * unit, accent)
    _stroke(draw, bridge, 4 * unit, accent)
    return image.resize((size, size), Image.Resampling.LANCZOS)


THERE = "#9fd8c4"
PHOTO_LEFT = 744
SLOGAN_SIZE = 94
# One country, two times: the two halves of the slogan.
PHOTOS = (
    (
        "images/country-backdrops/jp-mount-fuji-chureito-1200.webp",
        {"en": "Japan, today", "uk": "Японія сьогодні"},
    ),
    ("images/period-photos/jp-ginza-1971-1200.webp", {"en": "Tokyo, 1971", "uk": "Токіо, 1971"}),
)
CREDITS = "Photos: Ximonic (Simo Räsänen), CC BY-SA 4.0; Wilford Peloquin, CC BY 2.0; cropped"
SLOGANS = {
    "en": (
        (("Your money,", PAPER),),
        (("there", THERE), (" and ", PAPER), ("then", GOLD), (".", PAPER)),
        ("See what a sum buys in another country", "today, and what it meant in another year."),
    ),
    "uk": (
        (("Ваші гроші", PAPER),),
        (("там", THERE), (" і ", PAPER), ("тоді", GOLD), (".", PAPER)),  # noqa: RUF001
        (
            "Дізнайтеся, що можна купити за вашу суму",
            "в іншій країні та чого вона була варта колись.",
        ),
    ),
}


def draw_link_picture(language: str) -> Image.Image:
    """What a messenger or a search page shows beside a link to the site."""

    canvas = Image.new("RGB", (WIDTH, HEIGHT), INK)
    draw = ImageDraw.Draw(canvas)
    half = HEIGHT // 2
    for index, (name, labels) in enumerate(PHOTOS):
        with Image.open(ROOT / "static" / name) as photo:
            size = (WIDTH - PHOTO_LEFT, half - 2)
            print_ = ImageOps.fit(photo.convert("RGB"), size, Image.Resampling.LANCZOS)
        top = index * (half + 2)
        canvas.paste(print_, (PHOTO_LEFT, top))
        label = labels[language]
        width = _length(label, "text", 24, 600)
        draw.rounded_rectangle(
            (PHOTO_LEFT + 20, top + 20, PHOTO_LEFT + 48 + width, top + 62), 8, fill=INK
        )
        _write(
            draw, (PHOTO_LEFT + 34, top + 50), label, role="text", size=24, weight=600, fill=PAPER
        )
    mark = draw_mark(76)
    canvas.paste(mark, (56, 50), mark)
    _write(
        draw,
        (148, 100),
        "Cultural Currency Converter",
        role="display",
        size=38,
        weight=500,
        fill=PAPER,
    )
    *title, lines = SLOGANS[language]
    baseline = 268
    for row in title:
        x = 60.0
        for text, ink in row:
            _write(
                draw, (x, baseline), text, role="display", size=SLOGAN_SIZE, weight=430, fill=ink
            )
            x += _length(text, "display", SLOGAN_SIZE, 430)
        baseline += 100
    for index, line in enumerate(lines):
        _write(
            draw,
            (62, 446 + index * 40),
            line,
            role="text",
            size=28,
            weight=450,
            fill="#dcd5c5",
        )
    _write(draw, (62, HEIGHT - 34), CREDITS, role="text", size=14, weight=450, fill="#a9b8ae")
    return canvas


def main() -> None:
    pictures = ROOT / "static" / "images" / "brand"
    pictures.mkdir(exist_ok=True)
    for language in SLOGANS:
        draw_link_picture(language).save(
            pictures / f"link-{language}.jpg", quality=86, optimize=True
        )
    folder = ROOT / "static" / "pwa"
    for size in (192, 512):
        tile = Image.new("RGB", (size, size), INK)
        mark = draw_mark(round(size * MARK_SHARE))
        corner = (size - mark.width) // 2
        tile.paste(mark, (corner, corner), mark)
        tile.save(folder / f"icon-{size}.png", optimize=True)
    (folder / "icon.svg").write_text(TAB_ICON, encoding="utf-8")


if __name__ == "__main__":
    main()
