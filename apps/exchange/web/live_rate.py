"""The answer that stands next to the sum: shown at once, and again after every change.

The page opens with the last rate kept here, so opening it asks no outside service. When that rate
is not fresh, the page asks this address for the newest one after it has been drawn.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal

from django import forms
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.views.decorators.http import require_safe

from apps.common.number_text import group_thousands, lost_in_rounding, shorten_rate
from apps.countries.models import Currency
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.domain import (
    DEFAULT_SOURCE_POLICY,
    ConversionResult,
    FxDomainError,
    RateQuote,
    convert_amount,
    same_currency_quote,
)
from apps.exchange.forms import BY_CURRENCY, parse_amount_text
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion
from apps.exchange.web.by_currency import (
    MoneyAlone,
    money_alone,
    official_rate_caution,
    remember_money,
)

logger = logging.getLogger("cultural_currency.exchange")

LAST_PAIR_COOKIE = "last-pair"
_PAIR_FIELDS = ("source_currency", "source_country", "destination_currency", "destination_country")
_OPENING_PAIR = "EUR-FI-JPY-JP"
_ONE_YEAR = 365 * 24 * 60 * 60
# A rate read this recently is not asked for again; the gateway keeps to the same hours.
NEWEST_FOR = timedelta(hours=6)


@dataclass(frozen=True, slots=True)
class LiveRate:
    """What stands next to the sum: the answer, the rate both ways, its day, or the reason why not."""

    code: str = ""
    sign: str = ""
    answer: str = ""
    rate_line: str = ""
    back_line: str = ""
    date_line: str = ""
    note: str = ""
    # Why a figure that is right may still not be the one a person gets.
    caution: str = ""
    # Only when currencies were chosen without countries.
    alone: MoneyAlone = field(default_factory=MoneyAlone)
    ask_newest: bool = False

    @property
    def size(self) -> str:
        return sum_size(self.answer)


def sum_size(text: str) -> str:
    """Smaller figures for a longer sum, so that it stays on its plate. The script does the same."""

    return "very-long" if len(text) > 8 else "long" if len(text) > 6 else ""


def _readable_unit(rate: Decimal) -> Decimal:
    """1, or the round sum that is worth something: 100 JPY = 0.57 EUR, not 1 JPY = 0.0057 EUR."""

    unit = Decimal(1)
    while rate * unit < Decimal("0.1") and unit < 1_000_000:
        unit *= 10
    return unit


def rate_line(base: str, quote: str, rate: Decimal) -> str:
    unit = _readable_unit(rate)
    # Five digits are more than anybody pays by; the full rate stands with the full answer.
    worth = (rate * unit).normalize(Context(prec=5)) if rate * unit < 10_000 else rate * unit
    return f"{group_thousands(format(unit, 'f'))} {base} = {group_thousands(shorten_rate(worth))} {quote}"


def _of_quote(quote: RateQuote) -> LiveRate:
    base, there = quote.base_currency, quote.quote_currency
    if base == there:
        return LiveRate(code=there, note=_("Both sides use the same currency."))
    return LiveRate(
        code=there,
        rate_line=rate_line(base, there, quote.rate),
        back_line=rate_line(there, base, 1 / quote.rate),
        date_line=_("Rate of %(day)s")
        % {"day": date_format(quote.effective_date, "SHORT_DATE_FORMAT")},
        caution=official_rate_caution(base, there),
    )


def _with_answer(live: LiveRate, amount: Decimal, output: Decimal, quote: RateQuote) -> LiveRate:
    smallest = lost_in_rounding(amount, output)
    same = quote.base_currency == quote.quote_currency
    return replace(
        live,
        sign="<" if smallest else "=" if same else "≈",
        answer=smallest or group_thousands(format(output, "f")),
    )


def live_result(
    result: ConversionResult, there: Currency | None, *, places: str | None = None
) -> LiveRate:
    """The same words for an answer that is already worked out in full."""

    live = _with_answer(
        _of_quote(result.quote), result.input_amount, result.output_amount, result.quote
    )
    return _without_places(live, result.quote, there, places)


def _without_places(
    live: LiveRate, quote: RateQuote, there: Currency | None, places: str | None
) -> LiveRate:
    """The table and the way to the prices, when the plates hold money without a country."""

    if places is None or there is None:
        return live
    unit = _readable_unit(quote.rate)
    return replace(live, alone=money_alone(quote, there, unit=unit, places=places))


def _live(quote: RateQuote, amount_text: str, base: Currency, there: Currency) -> LiveRate:
    live = _of_quote(quote)
    # An empty field is a sum being typed, not a mistake: the rate itself is still an answer.
    if not amount_text.strip():
        return live
    try:
        amount = parse_amount_text(amount_text, minor_units=base.minor_units)
        output = convert_amount(amount, quote, minor_units=there.minor_units)
    except forms.ValidationError as exc:
        return replace(live, note=str(exc.messages[0]))
    except FxDomainError:
        return replace(live, note=_("This sum is too large."))
    return _with_answer(live, amount, output, quote)


def _is_fresh(quote: RateQuote, now: datetime) -> bool:
    return quote.base_currency == quote.quote_currency or now - quote.fetched_at <= NEWEST_FOR


def kept_rate(
    amount_text: str,
    base: Currency | None,
    there: Currency | None,
    *,
    build_gateway: Callable[[], LatestQuoteGateway],
    now: datetime | None = None,
    ask: bool = True,
    places: str | None = None,
) -> LiveRate:
    """The answer from what is kept here. It never asks the provider.

    ``ask`` lets the page look for a newer one by itself. A page that has just failed to get it
    does not try again behind the message about that. ``places`` is None when countries are chosen.
    """

    if base is None or there is None:
        return LiveRate()
    current_time = now or datetime.now(UTC)
    if base.code == there.code:
        same = same_currency_quote(base.code, fetched_at=current_time)
        return _without_places(_live(same, amount_text, base, there), same, there, places)
    kept = build_gateway().stored(base.code, there.code, DEFAULT_SOURCE_POLICY, now=current_time)
    if kept is None:
        return LiveRate(code=there.code, ask_newest=ask)
    live = _without_places(_live(kept, amount_text, base, there), kept, there, places)
    return live if _is_fresh(kept, current_time) else replace(live, ask_newest=ask)


def read_last_pair(request: HttpRequest) -> dict[str, str]:
    """The two places of the last answer in this browser. The caller checks that they exist."""

    parts = request.COOKIES.get(LAST_PAIR_COOKIE, "").split("-")
    if len(parts) != len(_PAIR_FIELDS) or any(len(part) > 3 for part in parts):
        return {}
    return dict(zip(_PAIR_FIELDS, parts, strict=True))


def remember_pair(request: HttpRequest, response: HttpResponse, chosen: Mapping[str, str]) -> None:
    """So that the next visit opens with the two places the person last asked about.

    Two currencies without a country say as well that this person chooses by currency.
    """

    pair = "-".join(str(chosen.get(name) or "")[:3] for name in _PAIR_FIELDS)
    # Nobody has chosen anything yet: the page has only asked for the rate it opened with.
    unchosen = _OPENING_PAIR if LAST_PAIR_COOKIE not in request.COOKIES else ""
    if pair in {request.COOKIES.get(LAST_PAIR_COOKIE), unchosen}:
        return
    cookie = {
        "max_age": _ONE_YEAR,
        "httponly": True,
        "samesite": "Lax",
        "secure": settings.SESSION_COOKIE_SECURE,
    }
    response.set_cookie(LAST_PAIR_COOKIE, pair, **cookie)
    money = (str(chosen.get(f"{side}_currency") or "") for side in ("source", "destination"))
    remember_money(request, response, *money, **cookie)


def new_marks(request: HttpRequest, source: str, destination: str) -> dict[str, str]:
    """The plates whose engraved mark the page does not show yet, with their currencies.

    Each currency has its own mark. The page says which two it shows, so a plate changes its
    mark with its money, and not with every digit of a sum or every year of the slider.
    """

    marks = {"source": source, "destination": destination}
    return {side: code for side, code in marks.items() if request.GET.get(f"{side}_mark") != code}


def chosen_places(
    request: HttpRequest, *, in_use: bool = True
) -> tuple[dict[str, str], Currency | None, Currency | None]:
    """The two places of the form around the answer, and their money when we know it."""

    chosen = {name: str(request.GET.get(name) or "").upper().strip()[:3] for name in _PAIR_FIELDS}
    codes = chosen["source_currency"], chosen["destination_currency"]
    known = Currency.objects.filter(code__in=set(codes))
    found = {money.code: money for money in (known.filter(is_active=True) if in_use else known)}
    return chosen, found.get(codes[0]), found.get(codes[1])


@require_safe
def live_rate_view(
    request: HttpRequest, *, build_gateway: Callable[[], LatestQuoteGateway]
) -> HttpResponse:
    """The newest answer for the chosen places, without the rest of the page."""

    chosen, base, there = chosen_places(request)
    if base is None or there is None:
        live = LiveRate(note=_("Choose two currencies that are in use today."))
    else:
        try:
            quote = quote_conversion(
                amount=Decimal(1),
                base_currency=base.code,
                quote_currency=there.code,
                quote_minor_units=there.minor_units,
                gateway=build_gateway(),
            ).quote
            live = _live(quote, str(request.GET.get("amount") or "")[:64], base, there)
            if request.GET.get("choose") == BY_CURRENCY:
                places = str(request.GET.get("places") or "")[:5]
                live = _without_places(live, quote, there, places)
        except (FxProviderError, FxDomainError) as exc:
            logger.warning(
                "live_rate_unavailable",
                extra={"dependency": "fx", "error_code": exc.__class__.__name__},
            )
            live = LiveRate(
                code=there.code,
                note=_("We could not load this rate. Please try again in a minute."),
            )

    response = render(
        request,
        "components/converter/live_rate.html",
        {
            "live": live,
            "marks": new_marks(request, chosen["source_currency"], chosen["destination_currency"]),
        },
    )
    response["Cache-Control"] = "private, no-store"
    if base is not None and there is not None:
        remember_pair(request, response, chosen)
    return response
