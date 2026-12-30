"""Pictures worth a story: banknotes, days that changed money, unusual money and famous places.

Each picture has one short fact in our own words. ``quote`` keeps the exact words of the source that
the fact rests on. It is there for review and is never shown.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path

from django.templatetags.static import static
from django.urls import reverse
from django.utils.translation import gettext_noop

from apps.countries.photo_credits import commons_file_url

_DATA = Path(__file__).with_name("data") / "pictures.json"
PICTURE_WIDTHS = (640, 1200)
# How a kind is called above its pictures, in the order of the page.
KINDS = {
    "note": gettext_noop("Banknotes"),
    "event": gettext_noop("Days that changed money"),
    "odd": gettext_noop("Unusual money"),
    "landmark": gettext_noop("Famous places"),
}
MONEY_KINDS = ("note", "event", "odd")
# The first year of each time, newest last.
_TIMES = (
    (0, gettext_noop("Before 1700")),
    (1700, gettext_noop("1700s")),
    (1800, gettext_noop("1800s")),
    (1900, gettext_noop("1900–1949")),
    (1950, gettext_noop("1950 and later")),
)


_PUBLIC = {"CC0": "zero", "Public domain": "mark"}


@dataclass(frozen=True, slots=True)
class Picture:
    slug: str
    # Empty when the picture belongs to no country in our list.
    country_code: str
    kind: str
    # As people say it: "1713", "1880s". Empty for a place.
    when: str
    year: int
    title: str
    alt: str
    fact: str
    source_name: str
    source_url: str
    quote: str
    creator: str
    licence: str
    commons_file: str
    width: int
    height: int

    @property
    def url(self) -> str:
        return reverse("picture", kwargs={"slug": self.slug})

    @property
    def src(self) -> str:
        return self.file_url(PICTURE_WIDTHS[-1])

    @property
    def srcset(self) -> str:
        return ", ".join(f"{self.file_url(width)} {width}w" for width in PICTURE_WIDTHS)

    @property
    def file_page(self) -> str:
        return commons_file_url(self.commons_file)

    @property
    def licence_url(self) -> str:
        """The page of the licence: "CC BY-SA 3.0 de" is /licenses/by-sa/3.0/de/."""

        if self.licence in _PUBLIC:
            return f"https://creativecommons.org/publicdomain/{_PUBLIC[self.licence]}/1.0/"
        _cc, kind, *version = self.licence.lower().split()
        return f"https://creativecommons.org/licenses/{'/'.join([kind, *version])}/"

    @property
    def is_paper(self) -> bool:
        """Notes and coins are shown whole. A photograph may fill its frame."""

        return self.kind in ("note", "odd")

    def file_url(self, width: int) -> str:
        return static(f"images/pictures/{self.slug}-{width}.webp")


@cache
def all_pictures() -> tuple[Picture, ...]:
    """Money from the oldest to the newest, then places by country."""

    rows = json.loads(_DATA.read_text(encoding="utf-8"))
    order = tuple(KINDS)
    return tuple(
        sorted(
            (Picture(**row) for row in rows),
            key=lambda item: (
                order.index(item.kind),
                item.year,
                item.country_code,
                item.slug,
            ),
        )
    )


@cache
def _by_slug() -> dict[str, Picture]:
    return {picture.slug: picture for picture in all_pictures()}


def find_picture(slug: str) -> Picture | None:
    return _by_slug().get(slug)


def pictures_of(*, kind: str = "", country: str = "") -> tuple[Picture, ...]:
    return tuple(
        picture
        for picture in all_pictures()
        if (not kind or picture.kind == kind) and (not country or picture.country_code == country)
    )


def country_pictures(country: str, *, limit: int) -> tuple[Picture, ...]:
    """Money first, because that is what sets this apart from a travel guide."""

    return pictures_of(country=country)[:limit]


def by_time(pictures: Sequence[Picture]) -> list[tuple[str, list[Picture]]]:
    """Money pictures under the time they belong to. A time without pictures is left out."""

    ends = [first for first, _ in _TIMES[1:]] + [10_000]
    groups = (
        (label, [item for item in pictures if first <= item.year < end])
        for (first, label), end in zip(_TIMES, ends, strict=True)
    )
    return [(label, items) for label, items in groups if items]


def picture_of_the_day(today: date) -> Picture:
    """A different one each day, the same for everybody. It walks through money, not places."""

    money = [picture for picture in all_pictures() if picture.kind in MONEY_KINDS]
    # A step that shares no divisor with the length visits every picture before it repeats.
    step = next(number for number in (17, 19, 23, 29) if len(money) % number)
    return money[today.toordinal() * step % len(money)]


def pictures_for_today(today: date, count: int) -> tuple[Picture, ...]:
    """The picture of the day and a few from other times beside it."""

    money = pictures_of(kind="note") + pictures_of(kind="event") + pictures_of(kind="odd")
    first = money.index(picture_of_the_day(today))
    return tuple(money[(first + turn * len(money) // count) % len(money)] for turn in range(count))


def neighbours(picture: Picture) -> tuple[Picture, Picture]:
    """The picture before and after this one, round in a circle within its kind."""

    group = pictures_of(kind=picture.kind)
    place = group.index(picture)
    return group[place - 1], group[(place + 1) % len(group)]
