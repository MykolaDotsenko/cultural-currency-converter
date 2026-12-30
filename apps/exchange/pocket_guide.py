"""A place in one short page that a browser can keep: prices, a rate, a rule and how to pay.

It holds nothing about the person except the money they count in, so it may stay on a device.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import local_name, of_place
from apps.common.number_text import plain_amount
from apps.common.rate_sources import rate_sources_text
from apps.countries.models import Currency
from apps.culture.cash import load_cash
from apps.culture.city_profile import CityMoneyProfile, build_city_money_profile_component
from apps.culture.price_list import price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateQuote
from apps.exchange.money_feel import MoneyFeel
from apps.exchange.money_feel_presentation import build_head_rule_component, plain_number

MAX_HOLIDAYS = 3


def _home_text(price: TypicalPriceContext, rate: Decimal, home: Currency) -> str:
    ends = [price.amount_low]
    if price.amount_high is not None and price.amount_high != price.amount_low:
        ends.append(price.amount_high)
    texts = list(dict.fromkeys(plain_number(end / rate, digits=2) for end in ends))
    return f"{'–'.join(texts)} {home.code}"


def _cash_rows(there: Currency, *, rate: Decimal | None, home: Currency) -> tuple[dict, ...]:
    """The notes a person will be handed, each in their own money."""

    cash = load_cash().get(there.code)
    if cash is None or rate is None or there.code == home.code:
        return ()
    return tuple(
        {
            "note": f"{plain_amount(note)} {there.code}",
            "home": f"{plain_number(note / rate)} {home.code}",
        }
        for note in cash.notes
    )


def build_pocket_guide(
    profile: CityMoneyProfile,
    *,
    place: PricedCity,
    home: Currency,
    prices: Mapping[str, TypicalPriceContext],
    feel: MoneyFeel,
    quote: RateQuote | None,
    made_on: date,
) -> dict[str, object]:
    city = build_city_money_profile_component(profile)
    there = place.currency
    holidays = city["holiday_facts"]
    rate = None
    if quote is not None:
        # The larger number reads better: 1 EUR = 184 JPY, but 1 KWD = 3.2 USD.
        home_first = quote.rate >= 1
        value = quote.rate if home_first else 1 / quote.rate
        one, other = (home.code, there.code) if home_first else (there.code, home.code)
        rate = {
            "local_per_home": f"{quote.rate:f}",
            "sentence": f"1 {one} = {plain_number(value, digits=5)} {other}",
            "date": date_format(quote.effective_date, "SHORT_DATE_FORMAT"),
            "source": rate_sources_text(quote.provider_keys),
        }
    rule = build_head_rule_component(
        feel,
        home_code=home.code,
        local_code=there.code,
        rate_date=str(rate["date"]) if rate else "",
    )
    return {
        "title": city["scope_label"],
        "city": place.city.name,
        "country": place.city.country.name,
        "made": date_format(made_on, "SHORT_DATE_FORMAT"),
        "made_iso": made_on.isoformat(),
        "home_code": home.code,
        "local_code": there.code,
        "home_name": local_name(home.name),
        "local_name": local_name(there.name),
        "rate": rate,
        "rule": rule if rule["sentence"] and rate else None,
        "prices": [
            {
                "label": price.label,
                "detail": price.detail,
                "amounts": f"{price_amounts_text(price)} {price.currency_code}",
                "home": _home_text(price, quote.rate, home) if quote else "",
                "source": " · ".join(
                    part
                    for part in (
                        ""
                        if price.city_slug
                        else _("for the whole of %(country)s")
                        % {"country": of_place(price.country_name)},
                        price.source_name,
                        date_format(price.observed_at, "SHORT_DATE_FORMAT"),
                    )
                    if part
                ),
            }
            for price in prices.values()
        ],
        "cash": _cash_rows(there, rate=quote.rate if quote else None, home=home),
        "payment": city["payment"],
        "holidays": holidays["rows"][:MAX_HOLIDAYS] if holidays else (),
    }
