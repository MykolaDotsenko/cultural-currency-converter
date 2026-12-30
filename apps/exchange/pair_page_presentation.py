from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import in_place, local_name, of_place
from apps.common.data_text import local_text
from apps.common.number_text import group_thousands, shorten_rate
from apps.common.rate_sources import rate_sources_text
from apps.countries.models import Currency
from apps.countries.place_photos import chosen_photo
from apps.countries.scene_presentation import place_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.currency_stories import CurrencyStories, spoken_name
from apps.culture.presentation import purchase_count_text
from apps.culture.price_list import build_price_groups
from apps.culture.rate_teaser import build_rate_teaser, money_country
from apps.culture.services import TypicalPriceContext
from apps.exchange.money_feel import MoneyFeel
from apps.exchange.money_feel_presentation import (
    build_head_rule_component,
    money_feel_url,
    plain_number,
)
from apps.exchange.pair_page import CurrencyPair, PairRate, round_sum, sum_ladder


def pair_url(base: str, quote: str, name: str = "currency_pair") -> str:
    return reverse(name, kwargs={"base": base.lower(), "quote": quote.lower()})


def _money(value: Decimal, currency: Currency, *, exact: bool) -> str:
    """To the smallest coin at the rate of a day; three figures for an average."""

    if not exact:
        return f"{plain_number(value)} {currency.code}"
    amount = value.quantize(Decimal(1).scaleb(-currency.minor_units), rounding=ROUND_HALF_UP)
    text = format(amount, "f")
    if amount == amount.to_integral_value():
        text = text.partition(".")[0]
    return f"{group_thousands(text)} {currency.code}"


def _ladder(base: Currency, quote: Currency, rate: Decimal, *, exact: bool) -> dict[str, object]:
    return {
        "from": base.code,
        "to": quote.code,
        "rows": [
            {
                "amount": f"{plain_number(amount)} {base.code}",
                "result": _money(amount * rate, quote, exact=exact),
            }
            for amount in sum_ladder(base.code)
        ],
    }


def _four_figures(value: Decimal) -> Decimal:
    """An average carries no more meaning than this, however small one unit is."""

    return value.quantize(Decimal(1).scaleb(value.adjusted() - 3), rounding=ROUND_HALF_UP)


def _rate_component(pair: CurrencyPair, rate: PairRate) -> dict[str, object]:
    exact = rate.quote is not None
    line = f"1 {pair.base.code} = {shorten_rate(rate.rate)} {pair.quote.code}"
    if rate.quote is not None:
        day = date_format(rate.quote.effective_date, "SHORT_DATE_FORMAT")
        when = _("the rate of %(day)s") % {"day": day}
        source = rate_sources_text(rate.quote.provider_keys)
    else:
        line = _("1 %(code)s was %(shorten_rate)s %(code_2)s") % {
            "code": pair.base.code,
            "shorten_rate": shorten_rate(_four_figures(rate.rate)),
            "code_2": pair.quote.code,
        }
        when = _("the average rate of %(year)s") % {"year": rate.year}
        source = _("yearly averages")
    return {
        "result": _money(round_sum(pair.base.code) * rate.rate, pair.quote, exact=exact),
        "line": line,
        "when": when,
        "source": source,
        "of_the_day": exact,
        "ladders": [
            _ladder(pair.base, pair.quote, rate.rate, exact=exact),
            _ladder(pair.quote, pair.base, 1 / rate.rate, exact=exact),
        ],
    }


def build_pair_component(
    pair: CurrencyPair,
    rate: PairRate | None,
    *,
    prices: Mapping[str, TypicalPriceContext],
    feel: MoneyFeel | None,
    stories: CurrencyStories,
    others: Mapping[str, Currency],
) -> dict[str, object]:
    country = pair.there.city.country
    base, quote = pair.base.code, pair.quote.code
    rate_component = _rate_component(pair, rate) if rate else None
    return {
        "base": base,
        "quote": quote,
        "base_name": local_name(spoken_name(base, pair.base.name)),
        "quote_name": local_name(spoken_name(quote, pair.quote.name)),
        "to_quote": of_place(spoken_name(quote, pair.quote.name)),
        "amount": f"{plain_number(round_sum(base))} {base}",
        "amount_value": format(round_sum(base), "f"),
        "city": pair.there.city.name,
        "country_code": country.iso2,
        "country_name": country.name,
        "home_country_code": pair.home.city.country.iso2,
        "theme": country_theme_key(country.iso2),
        "scene": place_scene_component(country.iso2, pair.there.city.slug),
        "rate": rate_component,
        "price_groups": build_price_groups(
            prices.values(), equivalent_text=purchase_count_text if rate else None
        ),
        "rule": build_head_rule_component(
            feel, home_code=base, local_code=quote, rate_date=rate_component["when"]
        )
        if feel is not None and feel.rule is not None and rate_component
        else None,
        "rate_teaser": build_rate_teaser(
            home=money_country(base, prefer=[pair.home.city.country.iso2]),
            there=money_country(quote, prefer=[country.iso2]),
            amount=round_sum(base),
            money=base,
        ),
        "feel_url": money_feel_url(pair.home.token, pair.there.token),
        "stories": stories,
        "trail": f"{base} \u2192 {quote}",
        "url": pair_url(base, quote),
        "swap_url": pair_url(quote, base),
        "picture_url": pair_url(base, quote, "currency_pair_picture"),
        "others": [
            {
                "name": local_name(spoken_name(code, currency.name)),
                "code": code,
                "url": pair_url(base, code),
            }
            for code, currency in others.items()
            if code not in {base, quote}
        ],
        "description": _description(pair, rate_component),
    }


def _description(pair: CurrencyPair, rate: dict[str, object] | None) -> str:
    amount = f"{plain_number(round_sum(pair.base.code))} {pair.base.code}"
    there = pair.there.city.name
    if rate is None:
        return _(
            "What %(amount)s means %(there)s: everyday prices we have checked, with sources."
        ) % {"amount": amount, "there": in_place(there)}
    return _(
        "%(amount)s is about %(rate)s at %(rate_2)s. See what it buys %(there)s, with a "
        "source for every price."
    ) % {"amount": amount, "rate": rate["result"], "rate_2": rate["when"], "there": in_place(there)}


def build_pair_picture(pair: CurrencyPair, component: dict[str, object]) -> SharePicture:
    """The page as one picture, because messengers show a link by its picture."""

    rate = component["rate"]
    code = pair.there.city.country.iso2
    profile = country_theme_profile(code)
    examples = [
        f"{price['label']}: "
        + (str(price["equivalent"]).lower() if rate else f"{price['amounts']} {pair.quote.code}")
        for group in component["price_groups"]
        for price in group["prices"]
    ][:2]
    heading = (
        _("What it buys %(place)s") % {"place": in_place(component["city"])}
        if rate
        else _("What things cost there")
    )
    photo = chosen_photo(code, pair.there.city.slug)
    return SharePicture(
        kicker=_("%(upper)s%(component)s to %(component_2)s")
        % {
            "upper": component["base_name"][:1].upper(),
            "component": component["base_name"][1:],
            "component_2": component["to_quote"],
        },
        title=_("%(component)s is about") % {"component": component["amount"]}
        if rate
        else _("%(component)s in") % {"component": component["amount"]},
        figure=str(rate["result"]) if rate else str(component["city"]),
        lines=(heading, *examples) if examples else (),
        footnote=_("At %(rate)s. Cultural Currency Converter") % {"rate": rate["when"]}
        if rate
        else _("Cultural Currency Converter"),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=pair.quote.code,
        photo=photo.file if photo else None,
        photo_caption=f"{local_text(photo.title)}. {photo.author_line}" if photo else "",
    )
