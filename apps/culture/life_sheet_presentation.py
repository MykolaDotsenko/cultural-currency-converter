"""The sheet of a birth year: a wreath of lines that only this country and year can draw.

Every line is one year. It lies as far from the centre as shop prices stood that year, so calm
decades weave a dense band and a time of inflation leaves a wide gap. The sheet has no value, no
number and no signature, and it says so: nobody can take it for money.
"""

from __future__ import annotations

from decimal import Decimal

from apps.common.country_text import local_name
from apps.countries.engraving import wreath_line
from apps.countries.theme_profiles import country_theme_profile
from apps.culture.life_in_money import Life
from apps.culture.life_in_money_presentation import age_text, life_url
from apps.culture.rate_history import price_ratio
from apps.culture.time_machine import estimate_text, exact_text
from apps.culture.time_machine_presentation import factor_text

# The middle stays empty for the year itself.
_INNER = Decimal("0.44")
# How far each line turns against the one before it. Two mirrored turns cross and weave.
_TURN = Decimal("2.3")
_LATER_AGES = 4


def wreath(life: Life) -> list[dict[str, object]]:
    """The lines from the first year to the last: where each lies, how it turns, what it marks."""

    country = life.country.iso2
    years = range(life.first.year, life.today_year + 1)
    prices = {year: price_ratio(country, life.first.year, year) or Decimal(1) for year in years}
    highest = max(prices.values())
    changed = {change.year for change in life.changes}
    return [
        {
            "year": year,
            "size": f"{_INNER + (1 - _INNER) * prices[year] / highest:.4f}",
            "turn": f"{_TURN * index:.1f}",
            "back": f"{-_TURN * index:.1f}",
            "gold": year in changed,
        }
        for index, year in enumerate(years)
    ]


def build_life_sheet(life: Life) -> dict[str, object]:
    country, first = life.country, life.first
    profile = country_theme_profile(country.iso2)
    later = [stop for stop in life.stops if stop is not first][:_LATER_AGES]
    return {
        "country": country.name,
        "country_code": country.iso2,
        "born": life.born,
        "ink": country.iso2.lower() if profile else "",
        "line": wreath_line(f"{country.iso2}:{life.born}"),
        "years": wreath(life),
        "first_year": first.year,
        "today_year": life.today_year,
        "before_record": life.before_the_record,
        "amount": exact_text(life.amount, country.current_era),
        "money": estimate_text(first.trip.amount_then, first.trip.era),
        "factor": factor_text(first.trip.price_factor),
        "stops": [
            {
                "age": age_text(stop.age),
                "year": stop.year,
                "money": estimate_text(stop.trip.amount_then, stop.trip.era),
            }
            for stop in later
        ],
        "changes": [
            {
                "year": change.year,
                "before": local_name(change.before.name),
                "after": local_name(change.after.name),
                "same_name": change.before.name == change.after.name,
            }
            for change in life.changes
        ],
        "url": life_url(country.iso2, life.born, name="life_sheet"),
        "life_url": life_url(country.iso2, life.born),
        "picture_url": life_url(country.iso2, life.born, name="life_in_money_picture"),
    }
