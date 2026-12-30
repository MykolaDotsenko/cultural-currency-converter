"""Join the five photos at the top of the "five days" page into one picture, so it is one request.

Run by hand after a photo changes: ``python scripts/build_days_strip.py``. Wide screens get five
tall tiles side by side, phones five low ones under each other.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

PICTURES = Path(__file__).resolve().parent.parent / "static/images/pictures"
STRIP = PICTURES.parent / "five-days"
# The photo of each day and the point of it that must stay in view.
TILES = (
    ("berlin-bank-1923", (0.5, 0.4)),
    ("wall-street-1929", (0.5, 0.5)),
    ("sextillion-pengo", (0.5, 0.5)),
    ("decimal-day", (0.78, 0.5)),
    ("euro-starter-kit", (0.5, 0.5)),
)
WIDE_TILE = (384, 560)
LOW_TILE = (800, 236)


def _tiles(size: tuple[int, int]) -> list[Image.Image]:
    return [
        ImageOps.fit(
            Image.open(PICTURES / f"{name}-1200.webp").convert("RGB"),
            size,
            Image.Resampling.LANCZOS,
            centering=point,
        )
        for name, point in TILES
    ]


def main() -> None:
    wide = Image.new("RGB", (WIDE_TILE[0] * len(TILES), WIDE_TILE[1]))
    for place, tile in enumerate(_tiles(WIDE_TILE)):
        wide.paste(tile, (place * WIDE_TILE[0], 0))
    wide.save(STRIP / "wide.webp", quality=72, method=6)
    low = Image.new("RGB", (LOW_TILE[0], LOW_TILE[1] * len(TILES)))
    for place, tile in enumerate(_tiles(LOW_TILE)):
        low.paste(tile, (0, place * LOW_TILE[1]))
    low.save(STRIP / "low.webp", quality=72, method=6)


if __name__ == "__main__":
    main()
