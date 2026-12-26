"""What one named thing cost in a past year, or an honest way round when nobody wrote it down.

Only the Big Mac has a reviewed price for past years. For anything else the page says that the
price is missing, and takes today's checked price back with shop prices as a whole. That is a way to
feel the money of the year, never the price of the thing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _

from apps.common.country_text import in_place
from apps.common.data_text import local_text
from apps.culture.money_history import MONEY_COUNTRIES, MoneyCountry, load_money_history
from apps.culture.price_list import price_amounts_text
from apps.culture.services import TypicalPriceContext
from apps.culture.time_machine import (
    DIRECTION_NOW,
    DIRECTION_THEN,
    exact_text,
    first_burger_year,
    rounded,
)

BURGER = "burger"


@dataclass(frozen=True, slots=True)
class PastThing:
    """A thing somebody asked about, with today's checked price where there is one."""

    key: str
    name: str
    today: TypicalPriceContext | None = None
    city: str = ""

    def sum_for(self, iso2: str, year: int) -> tuple[Decimal, str] | None:
        """The sum to travel with: the price of that year, or today's price taken back."""

        era = MONEY_COUNTRIES[iso2].current_era
        if self.key == BURGER and (then := load_money_history().burger(iso2, year)):
            return then.price, DIRECTION_THEN
        if self.today is None or self.today.currency_code != era.code:
            return None
        high = self.today.amount_high or self.today.amount_low
        middle = (self.today.amount_low + high) / 2
        return rounded(middle, minor_units=era.minor_units), DIRECTION_NOW


def past_thing_component(
    thing: PastThing, iso2: str, year: int, *, own_sum: bool
) -> dict[str, object]:
    """The answer in one sentence and, below it, what the sum on the page then is."""

    country = MONEY_COUNTRIES[iso2]
    then = load_money_history().burger(iso2, year) if thing.key == BURGER else None
    today = thing.today
    if today is not None and today.currency_code != country.current_era.code:
        today = None
    notes = [_today_text(today, country)] if today else []
    name = capfirst(thing.name)
    if then is not None:
        lead = _("%(thing)s cost %(price)s here in %(year)s.") % {
            "thing": name,
            "price": exact_text(then.price, country.era(year)),
            "year": year,
        }
        return {"lead": lead, "note": " ".join(notes), "source": _source(today)}

    if thing.key == BURGER and (first := first_burger_year(iso2)) and first > year:
        notes.insert(0, _("Our record of its prices here starts in %(year)s.") % {"year": first})
    if not own_sum:
        notes.append(
            _(
                "Below, that money goes back in time with shop prices as a whole. This one "
                "price may have risen faster or slower."
            )
            if today
            else _("Below is what an ordinary sum of that year was worth.")
        )
    return {
        "lead": _("%(thing)s in %(year)s: we have no checked price from then.")
        % {"thing": name, "year": year},
        "note": " ".join(notes),
        "source": _source(today),
    }


def _today_text(price: TypicalPriceContext, country: MoneyCountry) -> str:
    era = country.current_era
    low, high = price.amount_low, price.amount_high
    if high and high != low:
        amount = f"{price_amounts_text(price)}\u00a0{price.currency_code}"
    else:
        amount = exact_text(low, era)
    return _("Today it costs %(price)s %(in_place)s.") % {
        "price": amount,
        "in_place": in_place(price.city or country.place),
    }


def _source(price: TypicalPriceContext | None) -> Mapping[str, str] | None:
    if price is None:
        return None
    return {
        "url": price.source_url,
        "name": local_text(price.source_name),
        "day": date_format(price.observed_at, "SHORT_DATE_FORMAT"),
    }
