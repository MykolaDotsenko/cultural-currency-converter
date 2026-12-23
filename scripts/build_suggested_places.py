"""Join the four suggested-place photographs of Plan into one file, so they cost one request.

Run it again after changing SUGGESTED_PLACES or one of the photographs:

    python scripts/build_suggested_places.py
"""

from pathlib import Path

from PIL import Image, ImageOps

IMAGES = Path(__file__).resolve().parents[1] / "static" / "images"
# The same order as SUGGESTED_PLACES in apps/exchange/web/place_preview.py.
SOURCES = (
    "country-gallery/jp-shibuya-crossing-960.webp",
    "country-backdrops/fr-eiffel-tower-1200.webp",
    "country-backdrops/th-wat-arun-1200.webp",
    "country-backdrops/us-statue-of-liberty-1200.webp",
)
TILE = (560, 420)


def main() -> None:
    sheet = Image.new("RGB", (TILE[0] * 2, TILE[1] * 2))
    for index, name in enumerate(SOURCES):
        with Image.open(IMAGES / name) as photo:
            tile = ImageOps.fit(photo.convert("RGB"), TILE, Image.Resampling.LANCZOS)
        sheet.paste(tile, ((index % 2) * TILE[0], (index // 2) * TILE[1]))
    target = IMAGES / "suggested-places.webp"
    sheet.save(target, "WEBP", quality=76, method=6)
    print(target.name, target.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
