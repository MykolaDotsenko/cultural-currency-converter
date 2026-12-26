"""What opens from the Culture button of a country: its places, its money and how people pay.

The button stands on the photograph from the first moment, so this window answers for itself. It
needs no conversion and asks no outside service: the guess uses the last rate kept here.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import ROUND_FLOOR, Context, Decimal
from urllib.parse import urlencode

from django import forms
from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_safe

from apps.common.data_text import local_text
from apps.common.number_text import bare_amount, group_thousands
from apps.countries.models import Country, Currency, primary_currency_for
from apps.countries.scene_presentation import (
    country_gallery_components,
    country_scene_component,
)
from apps.countries.theme_profiles import country_theme_profile
from apps.culture.currency_stories import (
    SPOKEN_NAMES,
    CurrencyStories,
    currency_stories,
    story_url,
)
from apps.culture.money_history import MONEY_COUNTRIES, CurrencyEra
from apps.culture.pictures import Picture, country_pictures
from apps.culture.price_list import price_amounts_text
from apps.culture.price_quality import MAX_PRICE_KINDS
from apps.culture.services import PaymentContext, TypicalPriceContext, build_destination_context
from apps.culture.time_machine_presentation import streets_over_years, trip_url
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.domain import DEFAULT_SOURCE_POLICY
from apps.exchange.forms import CurrentConversionForm, parse_amount_text
from apps.exchange.web.by_currency import country_behind
from apps.exchange.web.common import is_htmx

logger = logging.getLogger("cultural_currency.exchange")

# What people ask about first. A price that varies too much cannot be guessed.
_GUESSED = ("coffee", "casual_meal", "museum", "transit", "taxi", "burger", "lodging")
_WIDEST_RANGE = Decimal("1.5")
_WRONG = (Decimal("0.4"), Decimal("2.5"))
SIDES = ("source", "destination")
_YEAR = re.compile(r"\b(1[89]\d\d|20\d\d)\b")


@dataclass(frozen=True, slots=True)
class Guess:
    """One price to guess. The right answer stands in a different place for each country."""

    thing: str
    place: str
    options: tuple[tuple[str, bool], ...]
    price: str
    in_home_money: str
    how_many: str
    source_name: str
    source_url: str


@dataclass(frozen=True, slots=True)
class CultureWindow:
    country_code: str = ""
    country_name: str = ""
    theme: str = ""
    currency: Currency | None = None
    photos: list[dict[str, str]] = field(default_factory=list)
    stories: CurrencyStories | None = None
    guess: Guess | None = None
    payment: PaymentContext | None = None
    eras: tuple[CurrencyEra, ...] = ()
    era_note: CurrencyEra | None = None
    street: dict[str, object] | None = None
    pictures: tuple[Picture, ...] = ()
    links: list[tuple[str, str]] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return bool(self.country_code or (self.stories and self.stories.stories))


def culture_links(form: CurrentConversionForm) -> dict[str, str]:
    """The window of each half as a page of its own: for a new tab, and without scripts.

    A half has none when it holds money we have no story about.
    """

    names = ["amount", *(f"{side}_{part}" for side in SIDES for part in ("country", "currency"))]
    if form.by_currency:
        names.append("places")
    chosen = {name: str(form[name].value() or "") for name in names}
    query = {name: value for name, value in chosen.items() if value}
    return {
        side: f"{reverse('culture_window')}?{urlencode({'side': side, **query})}"
        for side in SIDES
        if (not form.by_currency and chosen[f"{side}_country"])
        or chosen[f"{side}_currency"] in SPOKEN_NAMES
    }


def _near(value: Decimal) -> str:
    """Two digits are enough to choose between: 5.7, 28, 340."""

    rounded = value.normalize(Context(prec=2))
    return group_thousands(format(rounded, "f"))


def _guess(
    prices: tuple[TypicalPriceContext, ...],
    *,
    turn: int,
    home: str,
    rate: Decimal | None,
    amount: Decimal | None,
) -> Guess | None:
    """``rate`` is how much of the local money one unit of ``home`` gives."""

    if not rate:
        return None
    fair = {
        price.category: price
        for price in reversed(prices)
        if price.amount_low > 0
        and (price.amount_high or price.amount_low) <= price.amount_low * _WIDEST_RANGE
    }
    price = next((fair[kind] for kind in _GUESSED if kind in fair), None)
    if price is None:
        return None
    high = price.amount_high or price.amount_low
    middle = (price.amount_low + high) / 2
    worth = middle / rate
    options = [(_near(worth * part), False) for part in _WRONG]
    options.insert(turn % 3, (_near(worth), True))
    abroad = price.currency_code != home
    count = (amount * rate / high).to_integral_value(ROUND_FLOOR) if amount else Decimal(0)
    return Guess(
        thing=local_text(price.label),
        place=price.city or price.country_name,
        options=tuple((f"{text} {home}", right) for text, right in options),
        price=f"{price_amounts_text(price)} {price.currency_code}",
        in_home_money=f"{_near(worth)} {home}" if abroad else "",
        how_many=_("%(amount)s %(code)s would pay for %(count)s.")
        % {
            "amount": bare_amount(amount),
            "code": home,
            "count": group_thousands(format(count, "f")),
        }
        if amount and count >= 2
        else "",
        source_name=price.source_name,
        source_url=price.source_url,
    )


def _street(country: str) -> dict[str, object] | None:
    """The oldest street on file, with the year to print large and the way to its prices."""

    streets = [street for street in streets_over_years(country) if "first" in street]
    if not streets or country not in MONEY_COUNTRIES:
        return None
    street = streets[0]
    taken = _YEAR.search(str(street["landmark"]))
    year = int(taken.group()) if taken else int(str(street["first"]))
    record = MONEY_COUNTRIES[country]
    # The picture may be older than the prices of that country.
    priced = max(year, record.eras[0].first_year)
    era = record.era(priced)
    return {
        **street,
        "year": year,
        "priced_year": priced,
        "url": trip_url(country, priced, era.sample_amount, ask=True),
    }


def culture_window(
    country_code: str,
    currency_code: str,
    *,
    home: str,
    amount_text: str,
    places: str,
    build_gateway: Callable[[], LatestQuoteGateway],
    today: date | None = None,
) -> CultureWindow:
    """``home`` is the money the reader thinks in: the other side, or this one at home."""

    if not country_code and currency_code:
        country_code = country_behind(currency_code, places)
    country = Country.objects.filter(iso2=country_code, is_active=True).first()
    # The money of the country itself, and not a dollar somebody has chosen to pay with there.
    money = primary_currency_for(country.iso2) if country else None
    money = money or Currency.objects.filter(code=currency_code).first()
    if money is None:
        return CultureWindow()
    stories = currency_stories((money.code,))[money.code]
    links = [(story_url(money.code), _("All about this money"))] if stories.stories else []
    if country is None:
        return CultureWindow(currency=money, stories=stories, links=links)

    base = Currency.objects.filter(code=home).first() or money
    rate = Decimal(1) if base.code == money.code else None
    if rate is None:
        kept = build_gateway().stored(
            base.code, money.code, DEFAULT_SOURCE_POLICY, now=datetime.now(UTC)
        )
        rate = kept.rate if kept else None
    try:
        amount = parse_amount_text(amount_text, minor_units=base.minor_units)
    except forms.ValidationError:
        amount = None

    context = build_destination_context(
        country_code=country.iso2,
        converted_amount=Decimal(0),
        quote_currency=money.code,
        as_of=today or timezone.localdate(),
        price_limit=MAX_PRICE_KINDS,
    )
    record = MONEY_COUNTRIES.get(country.iso2)
    eras = record.eras if record and len(record.eras) > 1 else ()
    today_scene = country_scene_component(country.iso2)
    guide = reverse("country_money_profile", kwargs={"country_code": country.iso2})
    theme = country_theme_profile(country.iso2)
    return CultureWindow(
        country_code=country.iso2,
        country_name=country.name,
        theme=theme.theme_key if theme else "",
        currency=money,
        photos=[*country_gallery_components(country.iso2), *([today_scene] if today_scene else [])],
        stories=stories,
        guess=_guess(
            context.prices,
            turn=sum(map(ord, country.iso2)),
            home=base.code,
            rate=rate,
            amount=amount,
        )
        if context
        else None,
        payment=context.payment if context else None,
        eras=eras,
        era_note=next((era for era in reversed(eras) if era.note), None),
        street=_street(country.iso2),
        pictures=country_pictures(country.iso2, limit=4),
        links=[(guide, _("Prices, cities and holidays")), *links],
    )


@require_safe
def culture_window_view(
    request: HttpRequest, *, build_gateway: Callable[[], LatestQuoteGateway]
) -> HttpResponse:
    """The window for one half of the converter, for its places as they are chosen now."""

    side = "source" if request.GET.get("side") == "source" else "destination"

    def chosen(name: str) -> str:
        return str(request.GET.get(name) or "").upper().strip()[:3]

    window, status = CultureWindow(), 200
    try:
        window = culture_window(
            chosen(f"{side}_country"),
            chosen(f"{side}_currency"),
            # A price at home is guessed in the money of home.
            home=chosen("source_currency") if side == "destination" else "",
            amount_text=str(request.GET.get("amount") or "")[:64] if side == "destination" else "",
            places=str(request.GET.get("places") or "").upper()[:5],
            build_gateway=build_gateway,
        )
        if not window.found:
            status = 404
    except DatabaseError as exc:
        logger.warning("culture_window_unavailable", extra={"error_code": exc.__class__.__name__})
        status = 503
    inside = is_htmx(request)
    response = render(
        request,
        "components/culture/culture_window.html" if inside else "pages/culture_window.html",
        {"window": window, "in_panel": inside},
        status=status,
    )
    response["Cache-Control"] = "private, no-store"
    patch_vary_headers(response, ["HX-Request"])
    return response
