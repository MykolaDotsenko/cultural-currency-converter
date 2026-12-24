"""Every reviewed photograph of a country, with a city's own pictures first."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from apps.common.data_text import local_text
from apps.countries.backdrops import BACKDROP_WIDTHS, country_backdrop
from apps.countries.gallery import GALLERY_WIDTHS, country_gallery
from apps.countries.scene_presentation import author_line, country_scene_component, photo_component


@dataclass(frozen=True, slots=True)
class PlacePhoto:
    # Stable inside one country, so a saved choice survives new photographs.
    key: str
    title: str
    author_line: str
    city_slug: str
    file: Path
    scene: dict[str, str]


def _file(static_path: str) -> Path:
    return Path(settings.BASE_DIR) / "static" / static_path


def place_photos(country_code: str, city_slug: str = "") -> tuple[PlacePhoto, ...]:
    """Photographs to choose from: those of the city itself, then the rest of the country."""

    photos: list[PlacePhoto] = []
    backdrop = country_backdrop(country_code)
    scene = country_scene_component(country_code)
    if backdrop is not None and scene is not None:
        photos.append(
            PlacePhoto(
                key=backdrop.slug,
                title=local_text(backdrop.landmark),
                author_line=author_line(backdrop),
                city_slug=backdrop.city_slug,
                file=_file(backdrop.static_path(BACKDROP_WIDTHS[-1])),
                scene=scene,
            )
        )
    photos += [
        PlacePhoto(
            key=photo.slug,
            title=local_text(photo.title),
            author_line=author_line(photo),
            city_slug=photo.city_slug,
            file=_file(photo.static_path(GALLERY_WIDTHS[-1])),
            scene=photo_component(photo),
        )
        for photo in country_gallery(country_code)
    ]
    # Sorting is stable: the landmark stays first unless the city has a picture of its own.
    return tuple(sorted(photos, key=lambda photo: not city_slug or photo.city_slug != city_slug))


def chosen_photo(country_code: str, city_slug: str = "", key: str = "") -> PlacePhoto | None:
    """The saved choice, or the first photograph when nothing was chosen or it is gone."""

    photos = place_photos(country_code, city_slug)
    return next((photo for photo in photos if photo.key == key), photos[0] if photos else None)
