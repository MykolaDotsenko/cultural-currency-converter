"""One sum in two to four places, signed so that a shared picture can never change.

The snapshot keeps the sum, the places, the rates with their dates and a few reviewed prices.
It has no account, trip, note or spending, and opening it never asks for a rate.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core import signing

from apps.culture.models import TypicalPriceCategory
from apps.culture.services import DestinationContext, TypicalPriceContext
from apps.exchange.domain import (
    ConversionResult,
    FxDomainError,
    normalize_currency_code,
    normalize_provider_keys,
)

_TOKEN_SALT = "exchange.share-places:v1"
# The web server refuses an address line above 4094 characters, and the path needs room too.
MAX_TOKEN_LENGTH = 3600
MIN_PLACES, MAX_PLACES = 2, 4
MAX_PRICE_ROWS = 3
_PLACE_TOKEN = re.compile(r"^[A-Z]{2}(?::[a-z0-9]+(?:-[a-z0-9]+)*)?$")


class PlacesShareTokenError(ValueError):
    """Raised when a shared comparison cannot be trusted or made."""


@dataclass(frozen=True, slots=True)
class SharedPrice:
    low: Decimal
    high: Decimal | None
    observed_at: date
    # Empty when the price is for the whole country.
    city: str
    source_name: str
    source_url: str


@dataclass(frozen=True, slots=True)
class SharedPlace:
    token: str
    name: str
    currency: str
    minor_units: int
    amount: Decimal
    rate: Decimal
    effective_date: date
    provider_keys: tuple[str, ...]
    stale: bool

    @property
    def country_code(self) -> str:
        return self.token.partition(":")[0]

    @property
    def city_slug(self) -> str:
        return self.token.partition(":")[2]


@dataclass(frozen=True, slots=True)
class SharedPriceRow:
    """One kind of purchase; a place without a reviewed price holds None."""

    category: TypicalPriceCategory
    prices: tuple[SharedPrice | None, ...]


@dataclass(frozen=True, slots=True)
class PlacesShareSnapshot:
    amount: Decimal
    currency: str
    minor_units: int
    places: tuple[SharedPlace, ...]
    rows: tuple[SharedPriceRow, ...]


@dataclass(frozen=True, slots=True)
class PlaceToShare:
    """What a result page already knows about one place."""

    token: str
    name: str
    minor_units: int
    conversion: ConversionResult
    context: DestinationContext | None


def _shared_rows(
    places: Sequence[PlaceToShare],
) -> list[tuple[str, list[TypicalPriceContext | None]]]:
    """Kinds of purchase that at least two places share, the best covered first."""

    first: list[dict[str, TypicalPriceContext]] = []
    order: list[str] = []
    for place in places:
        found: dict[str, TypicalPriceContext] = {}
        for price in place.context.prices if place.context is not None else ():
            if price.category != TypicalPriceCategory.OTHER:
                found.setdefault(price.category, price)
                if price.category not in order:
                    order.append(price.category)
        first.append(found)
    rows = [(category, [found.get(category) for found in first]) for category in order]
    covered = [row for row in rows if sum(price is not None for price in row[1]) >= 2]
    # Sorting is stable, so kinds with equal cover keep the order of the page.
    covered.sort(key=lambda row: sum(price is None for price in row[1]))
    return covered[:MAX_PRICE_ROWS]


def build_places_share_token(places: Sequence[PlaceToShare], *, source_minor_units: int) -> str:
    """Sign what the page already shows. An address that would be too long loses prices first."""

    if not MIN_PLACES <= len(places) <= MAX_PLACES:
        raise PlacesShareTokenError("A shared comparison needs two to four places.")
    first = places[0].conversion
    rows = _shared_rows(places)
    while True:
        sources: list[list[str]] = []

        def packed(price: TypicalPriceContext | None, known: list[list[str]]) -> list[Any] | None:
            if price is None:
                return None
            source = [price.source_name, price.source_url]
            if source not in known:
                known.append(source)
            return [
                format(price.amount_low, "f"),
                format(price.amount_high, "f") if price.amount_high is not None else None,
                price.observed_at.isoformat(),
                price.city if price.city_slug else "",
                known.index(source),
            ]

        payload = {
            "v": 1,
            "amount": format(first.input_amount, "f"),
            "currency": first.quote.base_currency,
            "units": source_minor_units,
            "places": [
                [
                    place.token,
                    place.name,
                    place.conversion.quote.quote_currency,
                    place.minor_units,
                    format(place.conversion.output_amount, "f"),
                    format(place.conversion.quote.rate, "f"),
                    place.conversion.quote.effective_date.isoformat(),
                    list(place.conversion.quote.provider_keys),
                    place.conversion.stale,
                ]
                for place in places
            ],
            "rows": [
                [category, [packed(price, sources) for price in prices]]
                for category, prices in rows
            ],
            "sources": sources,
        }
        token = signing.dumps(payload, salt=_TOKEN_SALT, compress=True)
        if len(token) <= MAX_TOKEN_LENGTH:
            return token
        if not rows:
            raise PlacesShareTokenError("This comparison is too long to share.")
        rows = rows[:-1]


def share_token_or_blank(places: Sequence[PlaceToShare], *, source_minor_units: int) -> str:
    """A result page stays useful when there is nothing to share, so it just shows no link."""

    try:
        return build_places_share_token(places, source_minor_units=source_minor_units)
    except PlacesShareTokenError:
        return ""


def _decimal(value: object, *, positive: bool = False) -> Decimal:
    if not isinstance(value, str) or len(value) > 128:
        raise ValueError("A shared number must be text.")
    number = Decimal(value)
    if not number.is_finite() or number < 0 or (positive and number == 0):
        raise ValueError("A shared number is out of range.")
    return number


def _units(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 4:
        raise ValueError("Shared minor units are out of range.")
    return value


def _flag(value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError("A shared flag must be true or false.")
    return value


def _place(raw: Any, *, source_currency: str) -> SharedPlace:
    token, name, currency, units, amount, rate, day, providers, stale = raw
    if not isinstance(token, str) or not _PLACE_TOKEN.fullmatch(token):
        raise ValueError("A shared place is not valid.")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("A shared place needs a name.")
    if not isinstance(providers, list):
        raise ValueError("Shared rate sources are not valid.")
    code = normalize_currency_code(currency)
    keys = normalize_provider_keys(providers)
    if not keys and code != source_currency:
        raise ValueError("A shared rate has no source.")
    return SharedPlace(
        token=token,
        name=name,
        currency=code,
        minor_units=_units(units),
        amount=_decimal(amount),
        rate=_decimal(rate, positive=True),
        effective_date=date.fromisoformat(day),
        provider_keys=keys,
        stale=_flag(stale),
    )


def _price(raw: Any, sources: list[tuple[str, str]]) -> SharedPrice | None:
    if raw is None:
        return None
    low, high, observed, city, index = raw
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise ValueError("A shared price has no source.")
    if not isinstance(city, str):
        raise ValueError("A shared price needs a city name or none.")
    name, url = sources[index]
    lowest = _decimal(low, positive=True)
    highest = _decimal(high, positive=True) if high is not None else None
    if highest is not None and highest < lowest:
        raise ValueError("A shared price range is upside down.")
    return SharedPrice(
        low=lowest,
        high=highest,
        observed_at=date.fromisoformat(observed),
        city=city,
        source_name=name,
        source_url=url,
    )


def _source(raw: Any) -> tuple[str, str]:
    name, url = raw
    if (
        not isinstance(name, str)
        or not isinstance(url, str)
        or not url.startswith(("https://", "http://"))
    ):
        raise ValueError("A shared price source is not valid.")
    return name, url


def load_places_share_token(token: str) -> PlacesShareSnapshot:
    """Open a shared comparison exactly as it was sent. It has no expiry, only its own dates."""

    if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_LENGTH:
        raise PlacesShareTokenError("The shared comparison is missing or too long.")
    try:
        payload = signing.loads(token, salt=_TOKEN_SALT)
    except signing.BadSignature as exc:
        raise PlacesShareTokenError("The shared comparison was changed.") from exc
    fields = {"v", "amount", "currency", "units", "places", "rows", "sources"}
    if not isinstance(payload, dict) or set(payload) != fields or payload["v"] != 1:
        raise PlacesShareTokenError("The shared comparison has an unknown form.")
    try:
        currency = normalize_currency_code(payload["currency"])
        places = tuple(_place(raw, source_currency=currency) for raw in payload["places"])
        sources = [_source(raw) for raw in payload["sources"]]
        rows = tuple(
            SharedPriceRow(
                category=TypicalPriceCategory(category),
                prices=tuple(_price(raw, sources) for raw in prices),
            )
            for category, prices in payload["rows"]
        )
        if not MIN_PLACES <= len(places) <= MAX_PLACES or len(rows) > MAX_PRICE_ROWS:
            raise ValueError("A shared comparison has the wrong size.")
        if len({place.token for place in places}) != len(places):
            raise ValueError("A shared comparison repeats a place.")
        if any(len(row.prices) != len(places) for row in rows):
            raise ValueError("A shared price row does not match its places.")
        return PlacesShareSnapshot(
            amount=_decimal(payload["amount"]),
            currency=currency,
            minor_units=_units(payload["units"]),
            places=places,
            rows=rows,
        )
    except (FxDomainError, InvalidOperation, IndexError, TypeError, ValueError) as exc:
        raise PlacesShareTokenError("The shared comparison is not valid.") from exc
