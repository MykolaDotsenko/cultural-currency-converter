"""The converter for a person who thinks in currencies and not in countries.

The two plates then carry only money: no photographs and no prices, but every currency our source
keeps up to date, a table of round sums and a way back to the places (ADR-052).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

from django.http import HttpRequest, HttpResponse, QueryDict
from django.urls import reverse
from django.utils.translation import gettext as _

from apps.common.country_text import in_place
from apps.common.number_text import group_thousands, lost_in_rounding
from apps.countries.currency_list import OFFICIAL_RATE_DIFFERS
from apps.countries.models import CountryCurrency, Currency
from apps.exchange.domain import FxDomainError, RateQuote, convert_amount
from apps.exchange.forms import BY_COUNTRY, BY_CURRENCY

RECENT_COOKIE = "recent-money"
RECENT_PLACES_COOKIE = "recent-places"
_MAX_RECENT = 6
# What a person holds in a hand: small notes, large notes, a month's rent.
_ROUND_SUMS = tuple(map(Decimal, (1, 5, 10, 20, 50, 100, 500, 1000)))
_SIDES = ("source", "destination")


@dataclass(frozen=True, slots=True)
class MoneyAlone:
    """What stands under the rate when only currencies are chosen."""

    sums: tuple[tuple[str, str], ...] = ()
    # "What this buys in Japan": the name inside its sentence, or nothing without a guide.
    buys_in: str = ""


def country_for_currency(currency_code: str, *, preferred: str = "") -> str:
    links = CountryCurrency.objects.current().filter(currency__code=currency_code).primary()
    if preferred:
        preferred_match = (
            links.filter(country__iso2=preferred).values_list("country__iso2", flat=True).first()
        )
        if preferred_match:
            return preferred_match
    return links.values_list("country__iso2", flat=True).first() or ""


def country_behind(currency_code: str, places: str) -> str:
    """The country a person came from, when this is its money; else the usual one for it."""

    before = [code for code in places.upper().split("-") if len(code) == 2]
    for code in before:
        # Marks and euros are both money of Germany, so any time in its history counts.
        if CountryCurrency.objects.filter(
            country__iso2=code, country__is_active=True, currency__code=currency_code
        ).exists():
            return code
    return country_for_currency(currency_code, preferred="FI")


def money_alone_url(source: str, destination: str, amount: Decimal | None = None) -> str:
    """The converter with two currencies and no countries."""

    params = {"load": "1"} if amount is None else {"convert": "1", "amount": format(amount, "f")}
    params |= {
        "source_currency": source,
        "destination_currency": destination,
        "choose": BY_CURRENCY,
    }
    return f"{reverse('converter')}?{urlencode(params)}"


def with_countries(data: QueryDict) -> QueryDict:
    """The same sum and money again, now with the countries they belong to."""

    payload = data.copy()
    payload["choose"] = BY_COUNTRY
    places = str(data.get("places") or "")
    for side in _SIDES:
        payload[f"{side}_country"] = country_behind(
            str(data.get(f"{side}_currency") or "").upper().strip(), places
        )
    return payload


def without_countries(data: QueryDict) -> QueryDict:
    payload = data.copy()
    payload["choose"] = BY_CURRENCY
    payload.pop("places", None)
    return payload


def round_sums(quote: RateQuote, there: Currency, unit: Decimal) -> tuple[tuple[str, str], ...]:
    """Ready answers for the sums people meet, so that nobody has to type them one by one."""

    rows = []
    for step in _ROUND_SUMS:
        amount = step * unit
        try:
            worth = convert_amount(amount, quote, minor_units=there.minor_units)
        except FxDomainError:
            return ()
        smallest = lost_in_rounding(amount, worth)
        rows.append(
            (
                f"{group_thousands(format(amount, 'f'))} {quote.base_currency}",
                f"{'< ' + smallest if smallest else group_thousands(format(worth, 'f'))}"
                f" {quote.quote_currency}",
            )
        )
    return tuple(rows)


def money_alone(quote: RateQuote, there: Currency, *, unit: Decimal, places: str) -> MoneyAlone:
    country = country_behind(there.code, places)
    name = (
        CountryCurrency.objects.filter(country__iso2=country)
        .values_list("country__name", flat=True)
        .first()
        if country
        else ""
    )
    same = quote.base_currency == quote.quote_currency
    return MoneyAlone(
        sums=() if same else round_sums(quote, there, unit),
        buys_in=in_place(name) if name else "",
    )


def official_rate_caution(*codes: str) -> str:
    """Said beside the rate itself: a figure nobody will get must not look like a promise."""

    affected = [code for code in dict.fromkeys(codes) if code in OFFICIAL_RATE_DIFFERS]
    if not affected:
        return ""
    return _(
        "This is the official rate of %(money)s. The rate you get on the spot may be very different."
    ) % {"money": ", ".join(affected)}


def recent_money(request: HttpRequest) -> list[str]:
    """The last currencies of this browser, newest first. The caller checks that they exist."""

    return _recent(request, RECENT_COOKIE, length=3)


def recent_places(request: HttpRequest) -> list[str]:
    """The last countries of this browser, newest first."""

    return _recent(request, RECENT_PLACES_COOKIE, length=2)


def _recent(request: HttpRequest, name: str, *, length: int) -> list[str]:
    # Each once, however the cookie was written.
    codes = dict.fromkeys(request.COOKIES.get(name, "").split("-"))
    return [code for code in codes if len(code) == length and code.isascii() and code.isalpha()][
        :_MAX_RECENT
    ]


def remember_money(
    request: HttpRequest, response: HttpResponse, *codes: str, **cookie: Any
) -> None:
    _remember(response, RECENT_COOKIE, codes, before=recent_money(request), cookie=cookie)


def remember_places(
    request: HttpRequest, response: HttpResponse, *codes: str, **cookie: Any
) -> None:
    _remember(response, RECENT_PLACES_COOKIE, codes, before=recent_places(request), cookie=cookie)


def _remember(
    response: HttpResponse,
    name: str,
    codes: Iterable[str],
    *,
    before: list[str],
    cookie: dict[str, Any],
) -> None:
    recent = list(dict.fromkeys([*(code for code in codes if code), *before]))[:_MAX_RECENT]
    if recent != before:
        response.set_cookie(name, "-".join(recent), **cookie)
