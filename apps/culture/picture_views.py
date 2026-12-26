"""The collection of pictures and one page for each of them."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.views.decorators.http import require_safe

from apps.common.country_text import local_order
from apps.common.data_text import local_text
from apps.countries.models import Country
from apps.countries.theme_profiles import country_theme_key
from apps.culture.pictures import (
    KINDS,
    Picture,
    all_pictures,
    by_time,
    country_pictures,
    find_picture,
    neighbours,
    picture_of_the_day,
    pictures_of,
)

# How many of each kind the first page shows before the link to all of them.
_TASTE = 6
# Up to this many of one kind stand together, without a heading for each century.
_ONE_WALL = 12


def _names() -> dict[str, str]:
    return dict(Country.objects.filter(is_active=True).values_list("iso2", "name"))


def _cards(items: Iterable[Picture], names: dict[str, str]) -> list[tuple[Picture, str]]:
    return [(item, names.get(item.country_code, "")) for item in items]


@require_safe
def pictures(request: HttpRequest) -> HttpResponse:
    """Without a choice: a taste of every kind. With one: everything that fits it."""

    names = _names()
    kind = str(request.GET.get("show") or "")
    kind = kind if kind in KINDS else ""
    country = str(request.GET.get("country") or "").upper()
    country = country if country in names else ""
    counts = Counter(picture.kind for picture in all_pictures())

    if country:
        found = pictures_of(country=country)
        groups = [
            (gettext(label), [item for item in found if item.kind == name], "")
            for name, label in KINDS.items()
        ]
        # A country is asked for as a whole, so a kind chosen before does not narrow it.
        kind = ""
    elif kind == "landmark":
        places = sorted(
            pictures_of(kind=kind), key=lambda item: local_order(names[item.country_code])
        )
        groups = [("", places, "")]
    elif kind:
        found = pictures_of(kind=kind)
        # A short list is one row of time; headings between two pictures only leave holes.
        periods = by_time(found) if len(found) > _ONE_WALL else [("", found)]
        groups = [(gettext(label) if label else "", items, "") for label, items in periods]
    else:
        today = timezone.localdate().toordinal()
        groups = []
        for name, label in KINDS.items():
            items = pictures_of(kind=name)
            if not items:
                continue
            # Another window onto the same kind each day, still from old to new.
            start = today * _TASTE % len(items)
            taste = sorted(
                (items + items)[start : start + min(_TASTE, len(items))], key=items.index
            )
            groups.append((gettext(label), taste, name))
    return render(
        request,
        "pages/pictures.html",
        {
            "groups": [
                {"title": title, "cards": _cards(items, names), "kind": name, "count": counts[name]}
                for title, items, name in groups
                if items
            ],
            "kinds": [
                {"name": name, "label": gettext(label), "count": counts[name]}
                for name, label in KINDS.items()
            ],
            "kind": kind,
            "kind_label": gettext(KINDS[kind]) if kind else "",
            "country": country,
            "country_name": names.get(country, ""),
            "countries": sorted(names.items(), key=lambda item: local_order(item[1])),
            "today": None if kind or country else picture_of_the_day(timezone.localdate()),
            "total": len(all_pictures()),
        },
    )


@require_safe
def picture(request: HttpRequest, slug: str) -> HttpResponse:
    found = find_picture(slug)
    if found is None:
        raise Http404("There is no such picture.")
    names = _names()
    before, after = neighbours(found)
    country = found.country_code if found.country_code in names else ""
    more = [
        item for item in country_pictures(country, limit=5) if country and item.slug != found.slug
    ]
    return render(
        request,
        "pages/picture.html",
        {
            "picture": found,
            "kind_label": gettext(KINDS[found.kind]),
            "country_name": names.get(country, ""),
            "country": country,
            "theme": country_theme_key(country) if country else "",
            "before": before,
            "after": after,
            "more": _cards(more[:4], {}),
            "guide_url": reverse("country_money_profile", kwargs={"country_code": country})
            if country
            else "",
            "social_preview": {
                "url": request.build_absolute_uri(found.src),
                "alt": local_text(found.alt),
            },
        },
    )
