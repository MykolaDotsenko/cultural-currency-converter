"""The groups of links at the foot of every page.

They lead to the pages that the main menu cannot hold. A new public page belongs here or in the
menu, so that a person can reach it from anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass

from django import template
from django.conf import settings
from django.http import HttpRequest
from django.urls import reverse
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

register = template.Library()

_Entry = tuple[str, str, Promise]

_GROUPS: tuple[tuple[Promise, tuple[_Entry, ...]], ...] = (
    (
        _("Rates"),
        (
            ("converter", "choose=currency", _("Currency converter")),
            ("historical_rates", "", _("Historical rates")),
            ("rates_through_time", "", _("Rates through time")),
        ),
    ),
    (
        _("Your trip"),
        (
            ("explore", "", _("Countries and cities")),
            ("is_it_enough", "", _("Is it enough?")),
            ("usual_day", "", _("A usual day there")),
            ("prices", "", _("Prices by city")),
            ("where_further", "", _("Where money buys more")),
            ("wallet", "", _("Notes and coins")),
            ("bill", "", _("A bill and a tip")),
            ("shopping_calculation", "", _("Shopping abroad")),
        ),
    ),
    (
        _("Money through time"),
        (
            ("money_atlas", "", _("Money atlas")),
            ("time_machine", "", _("Time machine")),
            ("life_in_money", "", _("The money of one life")),
            ("life_sheet", "", _("A birth year to print")),
            ("family_sum", "", _("A family sum")),
            ("five_days", "", _("Five days that changed money")),
            ("pictures", "", _("Money in pictures")),
            ("daily_riddle", "", _("Riddle of the day")),
        ),
    ),
    (
        _("About this site"),
        (
            ("how_it_works", "", _("How it works")),
            ("privacy", "", _("Privacy")),
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class FooterLink:
    url: str
    label: str | Promise
    current: bool = False


@dataclass(frozen=True, slots=True)
class FooterGroup:
    title: Promise
    links: tuple[FooterLink, ...]


def _link(entry: _Entry, request: HttpRequest | None) -> FooterLink:
    name, query, label = entry
    path = reverse(name)
    current = (
        request is not None
        and request.path == path
        and (not query or query in request.GET.urlencode().split("&"))
    )
    return FooterLink(f"{path}?{query}" if query else path, label, current)


@register.simple_tag(takes_context=True)
def footer_groups(context: template.Context) -> list[FooterGroup]:
    """Every group with its links. The address to write to is shown only when there is one."""
    request = context.get("request")
    groups = [
        FooterGroup(title, tuple(_link(entry, request) for entry in entries))
        for title, entries in _GROUPS
    ]
    if settings.PRIVACY_CONTACT:
        about = groups[-1]
        write = FooterLink(f"mailto:{settings.PRIVACY_CONTACT}", _("Write to us"))
        groups[-1] = FooterGroup(about.title, (*about.links, write))
    return groups
