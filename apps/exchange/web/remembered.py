"""What this browser asked last, so that no page asks a person for it again.

Two cookies, both unreadable for scripts. ``last-pair`` says who the person is: two currencies and
two countries, kept for a year. ``this-visit`` says what they are asking now: a sum, its money and
a place. It goes after two hours, because an old sum would only surprise.

A value named in an address always wins, and a page that finds nothing here keeps its own example.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django import forms
from django.conf import settings
from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse

from apps.accounts.preferences import home_currency_code
from apps.common.number_text import bare_amount
from apps.countries.models import Currency
from apps.exchange.forms import parse_amount_text
from apps.exchange.pair_page import round_sum
from apps.exchange.web.by_currency import remember_money, remember_places
from apps.exchange.web.common import is_htmx

LAST_PAIR_COOKIE = "last-pair"
VISIT_COOKIE = "this-visit"
_PAIR_FIELDS = ("source_currency", "source_country", "destination_currency", "destination_country")
_OPENING_PAIR = "EUR-FI-JPY-JP"
_OPENING_SUM = Decimal(100)
_ONE_YEAR = 365 * 24 * 60 * 60
_ONE_VISIT = 2 * 60 * 60
_VISIT_SHAPE = re.compile(
    r"(?P<amount>[0-9]{1,15}(?:\.[0-9]{1,3})?)?_(?P<currency>[A-Z]{3})"
    r"_(?P<place>[A-Z]{2}(?::[a-z0-9-]{1,60})?)?"
)


@dataclass(frozen=True, slots=True)
class Visit:
    """The question of this visit. The sum belongs to its currency and to no other."""

    amount: str = ""
    currency: str = ""
    place: str = ""

    @property
    def text(self) -> str:
        return f"{self.amount}_{self.currency}_{self.place}"


@dataclass(frozen=True, slots=True)
class Remembered:
    currency: str = ""
    country: str = ""
    place: str = ""
    # Known without a place as well, when the person chose by currency.
    place_currency: str = ""
    visit: Visit = Visit()

    @property
    def place_country(self) -> str:
        return self.place[:2]

    def sum_in(self, currency_code: str) -> str:
        """100 euros are not 100 yen, so a sum is only offered in the money it was asked in."""

        return self.visit.amount if self.visit.currency == currency_code else ""

    def money_among(self, codes: Collection[str]) -> str:
        return self.currency if self.currency in codes else ""


def read_last_pair(request: HttpRequest) -> dict[str, str]:
    """The two places of the last answer in this browser. The caller checks that they exist."""

    parts = request.COOKIES.get(LAST_PAIR_COOKIE, "").split("-")
    if len(parts) != len(_PAIR_FIELDS) or any(len(part) > 3 for part in parts):
        return {}
    return dict(zip(_PAIR_FIELDS, parts, strict=True))


def _read_visit(request: HttpRequest) -> Visit:
    found = _VISIT_SHAPE.fullmatch(request.COOKIES.get(VISIT_COOKIE, ""))
    return (
        Visit(**{name: text or "" for name, text in found.groupdict().items()})
        if found
        else Visit()
    )


def _account_money(request: HttpRequest) -> str:
    try:
        return home_currency_code(request.user) or ""
    except DatabaseError:
        return ""


def recall(request: HttpRequest) -> Remembered:
    """The question of this visit first, then the account, then the last pair of this browser.

    The caller checks that a currency or a place exists on its page.
    """

    kept = getattr(request, "_remembered", None)
    if isinstance(kept, Remembered):
        return kept
    visit, pair = _read_visit(request), read_last_pair(request)
    currency = visit.currency or _account_money(request) or pair.get("source_currency", "")
    there = pair.get("destination_country", "")
    place = visit.place or there
    remembered = Remembered(
        currency=currency,
        country=pair.get("source_country", "") if pair.get("source_currency") == currency else "",
        place=place,
        place_currency=pair.get("destination_currency", "") if place[:2] == there else "",
        visit=visit,
    )
    request._remembered = remembered  # type: ignore[attr-defined]
    return remembered


def guide_money(request: HttpRequest) -> str:
    """The person's money, when it is one of those the pages about places can use."""

    code = recall(request).currency
    return code if code and Currency.objects.with_guide().filter(code=code).exists() else ""


def starting_sum_and_money(request: HttpRequest, given: Mapping[str, Any]) -> dict[str, Any]:
    """The answers of a form about places, with its money and sum filled in where none were given."""

    filled = dict(given)
    money = filled.get("source_currency") or guide_money(request)
    if money:
        filled["source_currency"] = money
        if kept_sum := recall(request).sum_in(money):
            filled.setdefault("amount", kept_sum)
    return filled


def asked_here(request: HttpRequest) -> bool:
    """A link from a friend names the friend's money, so only what was asked on our pages counts."""

    return (
        request.method == "POST"
        or is_htmx(request)
        or request.headers.get("Sec-Fetch-Site") == "same-origin"
    )


def _cookie(max_age: int) -> dict[str, Any]:
    return {
        "max_age": max_age,
        "httponly": True,
        "samesite": "Lax",
        "secure": settings.SESSION_COOKIE_SECURE,
    }


def _readable_sum(text: str, currency_code: str) -> Decimal | None:
    minor_units = (
        Currency.objects.filter(code=currency_code, is_active=True)
        .values_list("minor_units", flat=True)
        .first()
    )
    if minor_units is None:
        return None
    try:
        return parse_amount_text(text, minor_units=minor_units)
    except forms.ValidationError:
        return None


def remember_visit(
    request: HttpRequest,
    response: HttpResponse,
    *,
    amount: Decimal | None,
    currency: str,
    place: str,
) -> None:
    """Keep a sum with its money and the place it was asked for, until the visit is over."""

    before = _read_visit(request)
    if place and place == before.place[:2]:
        # The same country again: the city chosen in it still stands.
        place = before.place
    visit = Visit(bare_amount(amount) if amount else "", currency, place)
    if _VISIT_SHAPE.fullmatch(visit.text):
        response.set_cookie(VISIT_COOKIE, visit.text, **_cookie(_ONE_VISIT))


def remember_pair(
    request: HttpRequest,
    response: HttpResponse,
    chosen: Mapping[str, str],
    *,
    amount_text: str | None = None,
    city_slug: str = "",
) -> None:
    """So that the next page opens with the places, and for now the sum, of the last question.

    Two currencies without a country say as well that this person chooses by currency.
    Without ``amount_text`` the caller knows nothing new about the sum, and the kept one stays.
    """

    pair = "-".join(str(chosen.get(name) or "")[:3] for name in _PAIR_FIELDS)
    # Nobody has chosen anything yet: the page has only asked for the rate it opened with.
    unchosen = _OPENING_PAIR if LAST_PAIR_COOKIE not in request.COOKIES else ""
    same_pair = pair in {request.COOKIES.get(LAST_PAIR_COOKIE), unchosen}

    currency = str(chosen.get("source_currency") or "")
    country = str(chosen.get("destination_country") or "")
    visit = _read_visit(request)
    kept_sum = visit.amount if visit.currency == currency else ""
    if amount_text is None:
        amount = Decimal(kept_sum) if kept_sum else None
    else:
        amount = _readable_sum(amount_text, currency)
    if amount in {_OPENING_SUM, round_sum(currency)} and not kept_sum:
        # The sum every page opens with was typed by nobody.
        amount = None
    if amount or visit.currency or not same_pair:
        place = f"{country}:{city_slug}" if country and city_slug else country
        remember_visit(request, response, amount=amount, currency=currency, place=place)
    if same_pair:
        return
    cookie = _cookie(_ONE_YEAR)
    response.set_cookie(LAST_PAIR_COOKIE, pair, **cookie)
    money = (str(chosen.get(f"{side}_currency") or "") for side in ("source", "destination"))
    remember_money(request, response, *money, **cookie)
    places = (str(chosen.get(f"{side}_country") or "") for side in ("source", "destination"))
    remember_places(request, response, *places, **cookie)
