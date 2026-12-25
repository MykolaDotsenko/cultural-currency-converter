"""Words for the price check. Where a price stands comes from `price_check.py`."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.common.country_text import country_in_sentence, in_place, place_label
from apps.common.number_text import bare_amount, plain_amount
from apps.common.rate_sources import rate_sources_text
from apps.countries.models import Currency
from apps.countries.scene_presentation import city_scene_component, country_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.price_list import build_price_groups, price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateQuote
from apps.exchange.price_check import CHECK_ITEMS, PriceCheck, PriceStanding, price_ends
from apps.exchange.usual_day import MoneyRange
from apps.exchange.usual_day_presentation import range_text

STANDING_WORDS: Mapping[PriceStanding, str] = {
    PriceStanding.BELOW: gettext_lazy("Below the usual range"),
    PriceStanding.WITHIN: gettext_lazy("In the usual range"),
    PriceStanding.ABOVE: gettext_lazy("Above the usual range"),
    PriceStanding.TOO_WIDE: gettext_lazy("Prices vary too much here to say"),
    PriceStanding.LESS: gettext_lazy("Less than the price we checked"),
    PriceStanding.SAME: gettext_lazy("About the price we checked"),
    PriceStanding.MORE: gettext_lazy("More than the price we checked"),
    PriceStanding.NO_PRICE: gettext_lazy("We have no price for this yet"),
}
# Drawing units of the scale. The picture is as wide as its place on the page.
_SCALE_WIDTH = 600
_SCALE_MARGIN = 14


def price_check_url(
    *, amount: Decimal, there: str, item: str = "", count: int = 1, home: str = ""
) -> str:
    query: dict[str, object] = {"amount": bare_amount(amount)}
    query["there"] = there
    if count != 1:
        query["count"] = count
    if home:
        query["home"] = home
    if item:
        query["item"] = item
    return f"{reverse('price_check')}?{urlencode(query)}"


def _local(value: Decimal, currency: Currency) -> str:
    unit = Decimal(1).scaleb(-currency.minor_units)
    return f"{plain_amount(value.quantize(unit, rounding=ROUND_HALF_UP))} {currency.code}"


def _where(price: TypicalPriceContext) -> str:
    if price.city_slug or price.city:
        return in_place(price.city)
    return _("across %(country_in_sentence)s") % {
        "country_in_sentence": country_in_sentence(price.country_name)
    }


def _note(check: PriceCheck, city: PricedCity) -> str:
    """What we checked, and how far this price is from it. Never why."""

    price, item = check.price, check.item
    if price is None:
        return _(
            "We have no checked price for %(one)s %(name)s, so we do not guess. Below you can see "
            "what we do know."
        ) % {"one": item.one, "name": in_place(city.city.name)}
    amounts = f"{price_amounts_text(price)} {price.currency_code}"
    this = _("This one") if check.count == 1 else _("Each of these")
    gap = _local(check.gap, city.currency)
    subject = capfirst(item.one)
    match check.standing:
        case PriceStanding.BELOW:
            found = _("%(this)s is %(gap)s below the bottom of that range.") % {
                "this": this,
                "gap": gap,
            }
        case PriceStanding.ABOVE:
            found = _("%(this)s is %(gap)s above the top of that range.") % {
                "this": this,
                "gap": gap,
            }
        case PriceStanding.WITHIN:
            found = _("%(this)s is inside that range.") % {"this": this}
        case PriceStanding.TOO_WIDE:
            return _(
                "%(subject)s %(where)s costs anything from %(replace)s. %(this)s is inside that "
                "range, but it is too wide to say more."
            ) % {
                "subject": subject,
                "where": _where(price),
                "replace": amounts.replace("–", _(" to ")),
                "this": this,
            }
        case PriceStanding.LESS:
            found = _("%(this)s costs %(gap)s less.") % {"this": this, "gap": gap}
        case PriceStanding.MORE:
            found = _("%(this)s costs %(gap)s more.") % {"this": this, "gap": gap}
        case _:
            found = _("%(this)s costs about the same.") % {"this": this}
    if check.standing in {PriceStanding.BELOW, PriceStanding.WITHIN, PriceStanding.ABOVE}:
        return _("%(subject)s %(where)s usually costs %(amounts)s. %(found)s") % {
            "subject": subject,
            "where": _where(price),
            "amounts": amounts,
            "found": found,
        }
    return _("We checked one price %(where)s: %(label)s, %(amounts)s. %(found)s") % {
        "where": _where(price),
        "label": price.label,
        "amounts": amounts,
        "found": found,
    }


def _scale(check: PriceCheck) -> dict[str, object] | None:
    """Where the checked range and this price fall on one line that starts at zero."""

    if check.price is None:
        return None
    low, high = price_ends(check.price)
    top = max(high, check.each)
    room = Decimal(_SCALE_WIDTH - 2 * _SCALE_MARGIN)

    def place(value: Decimal) -> int:
        return _SCALE_MARGIN + int((room * value / top).to_integral_value(rounding=ROUND_HALF_UP))

    start, end = place(low), place(high)
    if end - start < 6:
        # One checked price is a short mark, wide enough to be seen.
        start, end = start - 3, start + 3
    return {
        "width": _SCALE_WIDTH,
        "track_start": _SCALE_MARGIN,
        "track_width": _SCALE_WIDTH - 2 * _SCALE_MARGIN,
        "range_start": start,
        "range_width": end - start,
        "price": place(check.each),
        "is_range": low != high,
        "range_text": f"{price_amounts_text(check.price)} {check.price.currency_code}",
    }


def build_item_choices(
    prices: Mapping[str, TypicalPriceContext], *, chosen: str = ""
) -> list[dict[str, object]]:
    return [
        {
            "key": item.key,
            "name": item.name,
            "has_price": item.category in prices,
            "is_chosen": item.key == chosen,
        }
        for item in CHECK_ITEMS
    ]


def build_elsewhere(
    prices: Mapping[str, TypicalPriceContext],
    cities: Mapping[str, PricedCity],
    *,
    money: Currency,
    units_per_money: Mapping[str, Decimal],
) -> list[dict[str, object]]:
    """The same thing in other cities, in the money of the price tag where a rate is known."""

    rows = []
    for token, price in prices.items():
        city = cities[token]
        code = city.currency.code
        about = ""
        if code != money.code and (rate := units_per_money.get(code)):
            low, high = price_ends(price)
            worth = MoneyRange(low / rate, high / rate)
            about = range_text(worth, money.code, minor_units=money.minor_units)
        rows.append(
            {
                # An average of the whole country is never shown as the price of its main city.
                "place": place_label(city.city.name, city.city.country.name)
                if price.city_slug or price.city
                else city.city.country.name,
                "label": price.label,
                "text": f"{price_amounts_text(price)} {code}",
                "about": about,
                "source_name": price.source_name,
                "source_url": price.source_url,
                "observed": date_format(price.observed_at, "SHORT_DATE_FORMAT"),
            }
        )
    return rows


def build_price_board(prices: Iterable[TypicalPriceContext]) -> tuple[dict[str, object], ...]:
    return build_price_groups(prices)


def build_price_check(
    check: PriceCheck,
    *,
    city: PricedCity,
    home: Currency,
    quote: RateQuote | None,
    stale: bool,
) -> dict[str, object]:
    item, price, money = check.item, check.price, city.currency
    country = city.city.country
    hint = item.hint
    if price is not None and price.detail:
        hint = f"{hint} {price.detail}.".strip()
    if price is not None and not item.hint:
        hint = f"{price.label}. {hint}".strip()
    at_home = ""
    if quote is not None and home.code != money.code:
        paid = check.paid * quote.rate
        at_home = range_text(MoneyRange(paid, paid), home.code, minor_units=home.minor_units)
    return {
        "standing": check.standing.value,
        "word": STANDING_WORDS[check.standing],
        "note": _note(check, city),
        "paid": _local(check.paid, money),
        "each": _local(check.each, money) if check.count > 1 else "",
        "what": item.text(check.count),
        "one": item.one,
        "item": item.key,
        "city": city.city.name,
        "theme": country_theme_key(country.iso2),
        "scene": city_scene_component(country.iso2, city.city.slug)
        or country_scene_component(country.iso2),
        "currency_code": money.code,
        "at_home": at_home,
        "is_national": price is not None and not (price.city_slug or price.city),
        "country_name": country.name,
        "hint": hint,
        "scale": _scale(check),
        "source": None
        if price is None
        else {
            "name": price.source_name,
            "url": price.source_url,
            "observed": date_format(price.observed_at, "SHORT_DATE_FORMAT"),
        },
        "rate": {
            "date": date_format(quote.effective_date, "SHORT_DATE_FORMAT"),
            "source": rate_sources_text(quote.provider_keys),
        }
        if at_home and quote is not None
        else None,
        "stale": stale and bool(at_home),
        "url": price_check_url(
            amount=check.paid, there=city.token, item=item.key, count=check.count, home=home.code
        ),
    }
