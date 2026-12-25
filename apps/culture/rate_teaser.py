"""One line of yearly rates for the pages around it: how the same sum looked long ago and lately."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from django.utils.translation import gettext as _

from apps.culture.rate_history import (
    RATE_COUNTRIES,
    in_todays_money,
    money_named,
    rate_years,
    value_in_year,
)
from apps.culture.rates_through_time import VIEW_PLACES, VIEW_TIMES, RateQuestion, tell_rate_story
from apps.culture.rates_through_time_chart import spark_line
from apps.culture.rates_through_time_presentation import rate_text, rates_url
from apps.culture.time_machine import exact_text

# Far enough to surprise, near enough that most readers remember it.
_LOOK_BACK = 25


def money_country(code: str, *, prefer: Iterable[str] = ()) -> str:
    """The country a currency speaks for: one already named, or the only one that uses it.

    The euro belongs to many. Without a named country it is told as the money of Germany, the
    largest of them, because its line before 1999 has to be somebody's.
    """

    for country in prefer:
        if country in RATE_COUNTRIES and money_named(RATE_COUNTRIES[country], code):
            return country
    if code == "EUR":
        return "DE"
    users = [iso2 for iso2, country in RATE_COUNTRIES.items() if country.current_era.code == code]
    users = users or [iso2 for iso2, land in RATE_COUNTRIES.items() if money_named(land, code)]
    return users[0] if len(users) == 1 else ""


def build_rate_teaser(
    *, home: str, there: str, amount: Decimal, money: str, year: int = 0
) -> dict[str, object] | None:
    """The same sum in two years with the line between them, or nothing without a record.

    ``year`` is the year of an old conversion. Without it the line looks back from the latest year.
    """

    if home == there or not {home, there} <= RATE_COUNTRIES.keys() or amount <= 0:
        return None
    paid = money_named(RATE_COUNTRIES[home], money)
    years = rate_years(home, there)
    if paid is None or (year and year not in years) or years.last - years.first < 5:
        return None
    then = year or years.nearest(years.last - _LOOK_BACK)
    if then == years.last:
        return None
    view = VIEW_PLACES if year else VIEW_TIMES
    question = RateQuestion(view, home, there, then, years.last, amount, money=money)
    story = tell_rate_story(question)

    def result(one: int) -> str:
        # The sum is a sum of its own money, so only the rate changes between the years.
        value = story.line[one]
        return rate_text(value_in_year(value, story.there, one), story.there.era(one))

    # A rate held fixed for decades has no line worth a look.
    if max(story.line.values()) < min(story.line.values()) * Decimal("1.1"):
        return None
    words = {
        "sum": exact_text(amount, paid),
        "then": result(then),
        "year": then,
        "later": result(years.last),
        "later_year": years.last,
    }
    latest = story.home.era(years.last)
    if paid.code == latest.code:
        text = _("%(sum)s came to %(then)s in %(year)s and to %(later)s in %(later_year)s.")
    else:
        # Nobody carried marks in 2025: the sum goes on in the money that replaced them.
        text = _(
            "%(sum)s came to %(then)s in %(year)s. As %(now)s, the same money came to %(later)s "
            "in %(later_year)s."
        )
        words["now"] = rate_text(in_todays_money(amount, paid), latest)
    averages = _("These are averages of each year.")
    return {
        "href": rates_url(question),
        "span": f"{min(story.line)}–{max(story.line)}",
        "points": spark_line(story.line),
        "text": f"{text % words} {averages}",
    }
