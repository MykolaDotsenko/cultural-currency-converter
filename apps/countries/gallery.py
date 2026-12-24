"""Code-reviewed photographs that show more of a country than its landmark.

Every country ships at least five real photographs: the landmark from ``backdrops.py`` and the
pictures listed here. Like the landmark they are presentation only and never support a price,
payment or cultural claim. The files live in ``static/images/country-gallery``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from django.utils.translation import gettext as _

from apps.countries.gallery_catalog import GALLERY_ROWS
from apps.countries.photo_credits import commons_file_url

GALLERY_WIDTHS = (480, 960)
MINIMUM_PHOTOS_PER_COUNTRY = 5


class PhotoTopic(StrEnum):
    """What a photograph adds, so a set never shows the same thing five times."""

    CITY = "city"
    FOOD = "food"
    TRANSPORT = "transport"
    NATURE = "nature"


TOPIC_LABELS = {
    PhotoTopic.CITY: "City life",
    PhotoTopic.FOOD: "Food and markets",
    PhotoTopic.TRANSPORT: "Getting around",
    PhotoTopic.NATURE: "Beyond the city",
}


@dataclass(frozen=True, slots=True)
class CountryPhoto:
    country_code: str
    slug: str
    topic: PhotoTopic
    title: str
    alt: str
    creator: str
    licence: str
    source_url: str
    # Set only when the picture was taken in that city, so a city page shows its own place.
    city_slug: str = ""

    def static_path(self, width: int) -> str:
        return f"images/country-gallery/{self.country_code.lower()}-{self.slug}-{width}.webp"

    @property
    def author_line(self) -> str:
        return _("%(creator)s, %(licence)s, cropped") % {
            "creator": self.creator,
            "licence": self.licence,
        }

    @property
    def topic_label(self) -> str:
        return TOPIC_LABELS[self.topic]


def _build_galleries() -> dict[str, tuple[CountryPhoto, ...]]:
    galleries: dict[str, tuple[CountryPhoto, ...]] = {}
    for code, rows in GALLERY_ROWS.items():
        galleries[code] = tuple(
            CountryPhoto(
                country_code=code,
                slug=slug,
                topic=PhotoTopic(topic),
                title=title,
                alt=alt,
                creator=creator,
                licence=licence,
                source_url=commons_file_url(file_name),
                city_slug=city_slug,
            )
            for slug, topic, city_slug, title, alt, creator, licence, file_name in rows
        )
    return galleries


COUNTRY_GALLERIES = _build_galleries()


def country_gallery(country_code: str) -> tuple[CountryPhoto, ...]:
    return COUNTRY_GALLERIES.get(country_code.upper().strip(), ())
