from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.translation import gettext as _

from apps.common.country_text import in_place, local_name, local_order, of_place
from apps.common.number_text import plain_amount
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_profile
from apps.countries.world_map import map_sheets
from apps.culture.atlas import FIRST_YEAR, RECENT_YEAR, places_without_record, reach, tone
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.rate_history import RATE_COUNTRIES
from apps.culture.rates_through_time import VIEW_PLACES, RateQuestion
from apps.culture.rates_through_time_presentation import rates_url
from apps.culture.time_machine import estimate_text, exact_text, ratio_text
from apps.exchange.pair_page import round_sum

# The year the others are read against has nothing to tell about itself.
LAST_YEAR = RECENT_YEAR - 1
# The distance between two engraved lines: the closer they stand, the stronger the tone.
TONES = (
    ("3", 10),
    ("2", 17),
    ("1", 26),
    ("0", 44),
    ("-1", 26),
    ("-2", 17),
    ("-3", 10),
    ("home", 10),
    ("none", 24),
)


def atlas_key() -> tuple[tuple[str, str], ...]:
    """The words beside the tones, from the strongest to the weakest and back."""

    return (
        ("3", _("twice as far or more")),
        ("2", _("1.4 to 2 times")),
        ("1", _("a little further")),
        ("0", _("about the same")),
        ("-1", _("a little less")),
        ("-2", _("half to 0.7 as far")),
        ("-3", _("less than half")),
        ("none", _("no record")),
    )


def atlas_url(home: str, year: int, *, name: str = "money_atlas") -> str:
    return f"{reverse(name)}?{urlencode({'home': home, 'year': year})}"


def paint(home: str, year: int, code: str) -> str:
    """The name of the engraved tone of one country."""

    if code == home:
        return "home"
    step = tone(reach(home).get(code, {}).get(year))
    return "none" if step is None else str(step)


def _times_text(times: Decimal) -> str:
    """ "1.9 times" above one and "0.52 times" below it, where a tenth would be too coarse."""

    text = ratio_text(times) if times >= 1 else plain_amount(times.quantize(Decimal("0.01")))
    return f"\u00d7 {text}"


def _rows(home: str, year: int) -> list[dict[str, object]]:
    country = MONEY_COUNTRIES[home]
    today = country.current_era
    amount = round_sum(today.code)
    rows = []
    for code, years in reach(home).items():
        times = years.get(year)
        if times is None:
            continue
        there = MONEY_COUNTRIES[code]
        rows.append(
            {
                "code": code,
                "name": local_name(there.name),
                "times": times,
                "tone": paint(home, year, code),
                "figure": _times_text(times),
                "words": _("%(sum)s bought what takes %(now)s today")
                % {"sum": exact_text(amount, today), "now": estimate_text(amount * times, today)},
                "url": rates_url(RateQuestion(VIEW_PLACES, home, code, year, year, amount)),
            }
        )
    return sorted(rows, key=lambda row: (-row["times"], local_order(str(row["name"]))))


def _headline(home: str, year: int, rows: list[dict[str, object]]) -> str:
    origin = of_place(MONEY_COUNTRIES[home].place)
    if not rows:
        return _("%(year)s: we have no record of this year for money from %(origin)s") % {
            "year": year,
            "origin": origin,
        }
    best, worst = rows[0], rows[-1]
    if best["times"] > 1 / worst["times"]:
        return _("%(year)s: money from %(origin)s went furthest %(place)s") % {
            "year": year,
            "origin": origin,
            "place": in_place(MONEY_COUNTRIES[str(best["code"])].name),
        }
    return _("%(year)s: money from %(origin)s was weakest %(place)s") % {
        "year": year,
        "origin": origin,
        "place": in_place(MONEY_COUNTRIES[str(worst["code"])].name),
    }


def atlas_sheets(home: str, year: int) -> list[dict[str, object]]:
    return [
        {
            "sheet": sheet,
            "places": [(code, path, paint(home, year, code)) for code, path in sheet.places],
            "dots": [(code, x, y, paint(home, year, code)) for code, x, y in sheet.dots],
        }
        for sheet in map_sheets()
    ]


def build_atlas_component(home: str, year: int) -> dict[str, object]:
    rows = _rows(home, year)
    missing = places_without_record(home, year)
    return {
        "home": home,
        "home_name": local_name(MONEY_COUNTRIES[home].name),
        "year": year,
        "first": FIRST_YEAR,
        "last": LAST_YEAR,
        "recent": RECENT_YEAR,
        "headline": _headline(home, year, rows),
        "further": [row for row in rows if row["times"] >= 1],
        "less": [row for row in reversed(rows) if row["times"] < 1],
        "missing": sorted(local_name(RATE_COUNTRIES[code].name) for code in missing),
        "sheets": atlas_sheets(home, year),
        "url": atlas_url(home, year),
        "picture_url": atlas_url(home, year, name="money_atlas_picture"),
        "previous_url": atlas_url(home, year - 1) if year > FIRST_YEAR else "",
        "next_url": atlas_url(home, year + 1) if year < LAST_YEAR else "",
        # Hundredths, one for every year from the first: short enough to travel with the page.
        "figures": {
            "first": FIRST_YEAR,
            "home": home,
            "names": {code: local_name(country.name) for code, country in RATE_COUNTRIES.items()},
            "times": {
                code: [
                    int((years[one] * 100).quantize(Decimal(1))) if one in years else 0
                    for one in range(FIRST_YEAR, LAST_YEAR + 1)
                ]
                for code, years in reach(home).items()
            },
        },
    }


def build_atlas_picture(home: str, year: int) -> SharePicture | None:
    rows = _rows(home, year)
    if not rows:
        return None
    best = rows[0] if rows[0]["times"] > 1 / rows[-1]["times"] else rows[-1]
    profile = country_theme_profile(str(best["code"]))
    others = [row for row in (*rows[:2], *rows[-2:]) if row is not best][:3]
    return SharePicture(
        kicker=_("Money atlas"),
        title=_headline(home, year, rows),
        figure=str(best["figure"]),
        lines=(
            str(best["words"]),
            "  \u00b7  ".join(f"{row['name']} {row['figure']}" for row in others),
        ),
        footnote=_("Compared with %(year)s. Cultural Currency Converter") % {"year": RECENT_YEAR},
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=MONEY_COUNTRIES[str(best["code"])].current_era.code,
    )
