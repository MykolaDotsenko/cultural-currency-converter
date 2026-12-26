"""The answer next to the sum for a year in the past.

The figures of every year come together, so the slider under the sum only looks them up. They are
yearly averages kept in the application (ADR-048): no provider and no price record is asked for the
rate. What the sum bought then is a separate line with its own source (ADR-024).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from django import forms
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_safe

from apps.common.country_text import local_name
from apps.countries.models import Currency
from apps.culture.money_history import CurrencyEra, MoneyCountry
from apps.culture.rate_history import (
    RATE_COUNTRIES,
    in_todays_money,
    rate_years,
    value_in_year,
    year_rate,
)
from apps.culture.rate_teaser import money_country
from apps.culture.rates_through_time import VIEW_PLACES, RateQuestion
from apps.culture.rates_through_time_chart import spark_line
from apps.culture.rates_through_time_presentation import rates_url, what_it_bought
from apps.culture.time_machine import number_text, rounded
from apps.culture.time_machine_presentation import streets_over_years
from apps.exchange.forms import parse_amount_text
from apps.exchange.web.live_rate import chosen_places, new_marks, rate_line, remember_pair
from apps.exchange.web.old_money import first_day_text, money_then_text

# The slider opens here: far enough to surprise, near enough that most people remember it.
START_YEAR = 2000


@dataclass(frozen=True, slots=True)
class PastYear:
    """What stands under the slider, and everything the slider needs to move without asking."""

    year: int = 0
    announcement: str = ""
    rate_line: str = ""
    lines: list[str] = field(default_factory=list)
    other_reading: dict[str, str] | None = None
    bought: dict[str, str] | None = None
    years_url: str = ""
    first: int = 0
    # The codes of the two kinds of money in use that year.
    money: tuple[str, ...] = ()
    note: str = ""
    # For the script: figures of each year, names of the money, the line, photographs.
    figures: dict[str, object] = field(default_factory=dict)


def _figure(value: Decimal, era: CurrencyEra) -> str:
    amount = rounded(value, digits=5, minor_units=0 if value >= 100 else min(era.minor_units, 2))
    # A thousandth of a dollar still tells the story, so small values keep two digits.
    return number_text(amount or Decimal(f"{value:.1e}"))


def _code(era: CurrencyEra) -> str:
    """The code as people know it: "FIM" for the markka before and after it lost two zeros."""

    return era.code.split(" ")[0]


def _money_names(country: MoneyCountry) -> dict[str, str]:
    return {era.code: local_name(era.name) for era in country.eras}


def past_year(
    amount_text: str,
    chosen: dict[str, str],
    base: Currency,
    there: Currency,
    asked: int,
    *,
    places: str = "",
) -> PastYear:
    """The sum in the money of both countries in one year, or the reason why there is none."""

    home = money_country(base.code, prefer=[chosen["source_country"], *places.split("-")])
    abroad = money_country(there.code, prefer=[chosen["destination_country"], *places.split("-")])
    if not home or not abroad or home == abroad:
        return PastYear(note=_("We have no yearly rates for these two. Choose an exact day."))
    source, destination = RATE_COUNTRIES[home], RATE_COUNTRIES[abroad]
    years = rate_years(home, abroad)
    year = years.nearest(asked or START_YEAR)

    amount, note = None, ""
    if amount_text.strip():
        try:
            amount = parse_amount_text(amount_text, minor_units=base.minor_units)
        except forms.ValidationError as exc:
            note = str(exc.messages[0])

    def value(one: int, units: Decimal) -> Decimal:
        """A sum in the money of that year, in the money of that year across the border."""

        crossed = in_todays_money(units, source.era(one)) * year_rate(home, abroad, one)
        return value_in_year(crossed, destination, one)

    eras = {one: (source.era(one), destination.era(one)) for one in years.all()}
    figures: dict[str, object] = {
        "first": years.first,
        "last": years.last,
        "year": year,
        "line": spark_line({one: year_rate(home, abroad, one) for one in years.all()}),
        "years": {
            one: [
                paid.code,
                _figure(value(one, amount), got) if amount else "0" if amount == 0 else "",
                got.code,
            ]
            for one, (paid, got) in eras.items()
        },
        # How far back an exact day goes; the page itself does not ask for it.
        "since": first_day_text((home, base.code), (abroad, there.code)),
        "names": {"source": _money_names(source), "destination": _money_names(destination)},
        # A currency without its country has no street of its own.
        "photos": {
            side: streets_over_years(code) if chosen[f"{side}_country"] == code else []
            for side, code in (("source", home), ("destination", abroad))
        },
    }
    paid, got = eras[year]
    line = rate_line(_code(paid), _code(got), value(year, Decimal(1)))
    money = _code(paid), _code(got)
    first = PastYear(
        year=year, rate_line=line, money=money, first=years.first, note=note, figures=figures
    )
    if not amount:
        return first

    question = RateQuestion(VIEW_PLACES, home, abroad, year, years.last, amount, money=paid.code)
    words = {"amount": number_text(amount.normalize()), "day": str(year)}
    lines = []
    if _code(paid) != base.code:
        lines.append(
            money_then_text(
                "source",
                country=source.name,
                money=paid.name,
                code=_code(paid),
                chosen=base.code,
                **words,
            )
        )
    if _code(got) != there.code:
        lines.append(
            money_then_text(
                "destination",
                country=destination.name,
                money=got.name,
                code=_code(got),
                chosen=there.code,
                **words,
            )
        )
    result = value(year, amount)
    bought = what_it_bought(destination, year, result)
    return PastYear(
        year=year,
        announcement=f"{year}: {words['amount']} {_code(paid)} = {_figure(result, got)} {_code(got)}",
        rate_line=line,
        money=money,
        lines=lines,
        other_reading={
            "href": rates_url(
                RateQuestion(VIEW_PLACES, home, abroad, year, years.last, amount, money=base.code)
            ),
            "label": _("What if you mean %(amount)s %(chosen)s?")
            % {"amount": words["amount"], "chosen": base.code},
        }
        if _code(paid) != base.code and base.code == source.current_era.code
        else None,
        bought=bought,
        years_url=rates_url(question),
        first=years.first,
        figures=figures,
    )


@require_safe
def past_year_view(request: HttpRequest) -> HttpResponse:
    """The chosen places in one year, without the rest of the page."""

    chosen, base, there = chosen_places(request, in_use=False)
    asked = str(request.GET.get("year") or "")
    if base is None or there is None:
        past = PastYear(note=_("Choose two currencies."))
    else:
        past = past_year(
            str(request.GET.get("amount") or "")[:64],
            chosen,
            base,
            there,
            int(asked) if asked.isdecimal() and len(asked) == 4 else 0,
            places=str(request.GET.get("places") or "").upper()[:5],
        )
    # A plate shows the mark of the money on it: the markka in 1972, and not the euro of the form.
    money = past.money or (chosen["source_currency"], chosen["destination_currency"])
    response = render(
        request,
        "components/converter/past_year.html",
        {"past": past, "marks": new_marks(request, *money)},
    )
    response["Cache-Control"] = "private, no-store"
    if base is not None and there is not None and base.is_active and there.is_active:
        remember_pair(request, response, chosen)
    return response
