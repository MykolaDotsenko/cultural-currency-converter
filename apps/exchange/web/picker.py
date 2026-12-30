from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.countries.theme_profiles import currency_theme_key
from apps.exchange.forms import BY_CURRENCY, RATE_MODE_HISTORICAL
from apps.exchange.queries import (
    CurrencySearchOption,
    MoneyOption,
    search_currency_options,
    search_money,
)
from apps.exchange.web.by_currency import recent_money, recent_places

_SEARCH_LIMIT = 20
_EVERYTHING = 1000


@require_GET
def picker_options_view(request: HttpRequest) -> HttpResponse:
    side = request.GET.get("side", "")
    if side not in {"source", "destination"}:
        side = "source"

    query = " ".join(request.GET.get("q", "").split())[:80]
    historical_mode = request.GET.get("rate_mode") == RATE_MODE_HISTORICAL
    if request.GET.get("choose") == BY_CURRENCY:
        return _money_options(request, side, query, past=historical_mode)
    raw_requested_date = request.GET.get("requested_date", "")
    selected_date = None
    if historical_mode and raw_requested_date:
        try:
            selected_date = date.fromisoformat(raw_requested_date)
        except ValueError:
            selected_date = None

    preferred_country_code = request.GET.get(f"{side}_country", "").upper().strip()
    preferred_currency_code = request.GET.get(f"{side}_currency", "").upper().strip()
    found = search_currency_options(
        query=query,
        historical_mode=historical_mode,
        selected_date=selected_date,
        preferred_country_code=preferred_country_code,
        preferred_currency_code=preferred_currency_code,
        # Without a search the list is read by scrolling, so nothing may be missing from it.
        limit=_SEARCH_LIMIT if query else _EVERYTHING,
    )

    def is_chosen(option: CurrencySearchOption) -> bool:
        return (
            option.country_code == preferred_country_code
            and option.currency_code == preferred_currency_code
        )

    def shown(option: CurrencySearchOption) -> dict[str, object]:
        kind = f"country-{option.country_code}" if option.country_context else "currency"
        return {
            "id": f"{side}-{kind}-{option.currency_code}".lower(),
            "option": option,
            "chosen": is_chosen(option),
            "theme": "" if option.country_context else currency_theme_key(option.currency_code),
        }

    groups = (
        [("", found)] if query else _groups(found, chosen=is_chosen, recent=recent_places(request))
    )
    return render(
        request,
        "components/converter/picker_results.html",
        {
            "side": side,
            "query": query,
            "groups": [
                (title, [shown(option) for option in options])
                for title, options in groups
                if options
            ],
        },
    )


def _groups(
    found: Sequence[CurrencySearchOption],
    *,
    chosen: Callable[[CurrencySearchOption], bool],
    recent: Sequence[str],
) -> list[tuple[str, list[CurrencySearchOption]]]:
    """What is chosen now, the countries used last, then every country by name.

    Money without a country has a list of its own behind "Currencies" and is found by a search.
    """

    now = [option for option in found if chosen(option)]
    countries = [option for option in found if option.country_context and option not in now]
    lately = []
    for code in recent:
        # In a year long ago a country has several currencies; the one in use comes first.
        same = [option for option in countries if option.country_code == code]
        lately += sorted(same, key=lambda option: option.historical)[:1]
    rest = [option for option in countries if option not in lately]
    return [("", now), (_("Recent"), lately), (_("All countries"), rest)]


def _money_options(request: HttpRequest, side: str, query: str, *, past: bool) -> HttpResponse:
    """The same list for a person who chooses currencies and not countries."""

    chosen = request.GET.get(f"{side}_currency", "").upper().strip()
    found = search_money(query=query, past=past, recent=recent_money(request))

    def shown(option: MoneyOption) -> dict[str, object]:
        return {
            "option": option,
            "chosen": option.code == chosen,
            "theme": currency_theme_key(option.code),
        }

    groups = [
        (_("Recent"), found.recent),
        (_("Often chosen"), found.often),
        # The answer to a search needs no name: it is what was asked for.
        ("" if query else _("Other currencies"), found.others),
    ]
    return render(
        request,
        "components/converter/picker_money.html",
        {
            "side": side,
            "query": query,
            "groups": [
                (title, [shown(option) for option in options])
                for title, options in groups
                if options
            ],
        },
    )
