from __future__ import annotations

from decimal import ROUND_DOWN, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.common.country_text import in_place, local_name
from apps.common.counts import times_text
from apps.common.data_text import local_text, money_words
from apps.common.number_text import group_thousands
from apps.countries.place_photos import place_photos
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.money_history import CurrencyEra, MoneyCountry
from apps.culture.period_photos import period_photo
from apps.culture.rate_history import (
    RATE_COUNTRIES,
    in_todays_money,
    price_ratio,
    price_years,
    rate_years,
    value_in_year,
)
from apps.culture.rates_through_time import (
    VIEW_BOTH,
    VIEW_PLACES,
    VIEW_TIMES,
    VIEWS,
    RateQuestion,
    RateStory,
    other_country,
    tell_rate_story,
    view_years,
)
from apps.culture.rates_through_time_chart import build_rate_line
from apps.culture.time_machine import (
    estimate_text,
    exact_text,
    number_text,
    ratio_text,
    rounded,
)
from apps.culture.time_machine_presentation import place_scene, streets_over_years, trip_url
from apps.culture.trip_in_year_presentation import photo_file

VIEW_LABELS = {
    VIEW_PLACES: gettext_lazy("Two countries"),
    VIEW_TIMES: gettext_lazy("Two years"),
    VIEW_BOTH: gettext_lazy("Both at once"),
}
VIEW_QUESTIONS = {
    VIEW_PLACES: gettext_lazy("What was a sum from one country in another, in the same year?"),
    VIEW_TIMES: gettext_lazy(
        "What did the same foreign money cost in one country, then and later?"
    ),
    VIEW_BOTH: gettext_lazy(
        "Change money in one year. What do the same purchases cost there in another?"
    ),
}
# Why the line of a country starts later than the others.
START_NOTES = {
    "AE": gettext_lazy("The dirham began in May 1973, so its first full year is 1974."),
    "BR": gettext_lazy("The real began in July 1994, so its first full year is 1995."),
    "CN": gettext_lazy(
        "Until 1994 China had an official and a market rate side by side, so we start there."
    ),
    "CZ": gettext_lazy("Czechia has had its own koruna since 1993."),
    "ID": gettext_lazy("The record of the rupiah starts in 1967."),
    "PL": gettext_lazy("Until 1990 the Polish state set several rates at once, so we start there."),
    "UA": gettext_lazy("The hryvnia began in September 1996, so its first full year is 1997."),
}
JOURNEYS = (
    (
        RateQuestion(VIEW_TIMES, "US", "UA", 1997, 2025, Decimal(100)),
        gettext_lazy("The dollar in Ukraine"),
    ),
    (
        RateQuestion(VIEW_BOTH, "IT", "US", 1970, 2025, Decimal(10000), "ITL"),
        gettext_lazy("Lire sent to America"),
    ),
    (
        RateQuestion(VIEW_PLACES, "DE", "FR", 1972, 1972, Decimal(100), "DEM"),
        gettext_lazy("Across the Rhine with marks"),
    ),
    (
        RateQuestion(VIEW_TIMES, "GB", "US", 1960, 1985, Decimal(1)),
        gettext_lazy("The pound’s long slide"),  # noqa: RUF001
    ),
    (
        RateQuestion(VIEW_TIMES, "US", "TR", 1980, 2025, Decimal(1)),
        gettext_lazy("The lira that lost six zeros"),
    ),
    (
        RateQuestion(VIEW_PLACES, "FI", "SE", 1968, 1968, Decimal(100), "FIM"),
        gettext_lazy("A ferry from Finland to Sweden"),
    ),
)


def rates_url(question: RateQuestion, *, name: str = "rates_through_time") -> str:
    query: dict[str, object] = {"view": question.view, "from": question.home, "to": question.there}
    query["year"] = question.year
    if question.view != VIEW_PLACES:
        query["later"] = question.later
    query["amount"] = f"{question.amount.normalize():f}"
    if question.money:
        query["money"] = question.money
    return f"{reverse(name)}?{urlencode(query)}"


def rate_text(value: Decimal, era: CurrencyEra) -> str:
    """A yearly average is exact enough for whole units, and for cents on a small sum."""

    digits, minor = (5, 0) if value >= 100 else (5, min(era.minor_units, 2))
    amount = rounded(value, digits=digits, minor_units=minor)
    return (
        money_words(era.template, amount, number_text(amount))
        if amount
        else estimate_text(value, era)
    )


def _in_money_of(story: RateStory, value: Decimal, year: int) -> str:
    """A value of the line in the money people of the other country held that year."""

    era = story.there.era(year)
    text = estimate_text if story.view == VIEW_BOTH else rate_text
    return text(value_in_year(value, story.there, year), era)


def _in_money_of_today(story: RateStory, value: Decimal, year: int) -> str:
    """The same in the money used now, when the money itself has changed since."""

    today = story.there.current_era
    if story.there.era(year).code == today.code:
        return ""
    # A thousandth of a lira still tells the story, so small values keep two digits.
    small = value < Decimal("0.01")
    text = money_words(today.template, value, number_text(Decimal(f"{value:.1e}"))) if small else ""
    return _("%(value)s when counted in %(plural)s") % {
        "value": text or rate_text(value, today),
        "plural": local_text(today.plural),
    }


def _figure(story: RateStory, year: int) -> dict[str, str]:
    value = story.line[year]
    return {
        "figure": _in_money_of(story, value, year),
        "also": _in_money_of_today(story, value, year),
    }


def _money_choices(country: MoneyCountry) -> list[CurrencyEra]:
    """Every money of a country once, the oldest first."""

    return list({era.code: era for era in country.eras}.values())


def money_choices(code: str) -> list[tuple[str, str]]:
    eras = _money_choices(RATE_COUNTRIES[code])
    if len(eras) < 2:
        return []
    return [
        (era.code, f"{local_name(era.name)} ({era.first_year}–{era.last_year or ''})")
        for era in eras
    ]


def _changed(story: RateStory, **changes: object) -> str:
    fields: dict[str, object] = {
        "view": story.view,
        "home": story.home.iso2,
        "there": story.there.iso2,
        "year": story.year,
        "later": story.later,
        "amount": story.amount,
        "money": story.money.code if len(_money_choices(story.home)) > 1 else "",
    }
    return rates_url(RateQuestion(**{**fields, **changes}))  # type: ignore[arg-type]


def _tabs(story: RateStory) -> list[dict[str, object]]:
    tabs = []
    for view in VIEWS:
        there = story.there.iso2
        if view == VIEW_BOTH and price_years(there) is None:
            there = other_country(story.home.iso2)
        spans = view_years(view, story.home.iso2, there)
        year, later = story.year, story.later
        if spans:
            year = spans[0].nearest(year)
            later = spans[1].nearest(later) if story.view != VIEW_PLACES else spans[1].last
        tabs.append(
            {
                "label": VIEW_LABELS[view],
                "url": _changed(story, view=view, there=there, year=year, later=later),
                "current": view == story.view,
            }
        )
    return tabs


def _percent(ratio: Decimal) -> str:
    change = abs(ratio - 1) * 100
    if ratio < 1 and change >= Decimal("99.5"):
        # Something is always left, and "100% less" would say that nothing is.
        return group_thousands(f"{change.quantize(Decimal('0.1'), ROUND_DOWN)}") + "%"
    return f"{change:.0f}%"


def _then_and_later(story: RateStory) -> list[str]:
    """How much dearer the foreign sum became, and whether shop prices moved as far."""

    amount = exact_text(story.amount, story.money)
    ratio = story.later_result / story.result
    words = {"amount": amount, "year": story.year, "later": story.later}
    if ratio >= 2:
        first = _("In %(later)s %(amount)s cost %(times)s as much as in %(year)s.") % (
            words | {"times": times_text(ratio_text(ratio))}
        )
    elif ratio >= Decimal("1.01"):
        first = _("In %(later)s %(amount)s cost %(percent)s more than in %(year)s.") % (
            words | {"percent": _percent(ratio)}
        )
    elif ratio <= Decimal("0.99"):
        first = _("In %(later)s %(amount)s cost %(percent)s less than in %(year)s.") % (
            words | {"percent": _percent(ratio)}
        )
    else:
        first = _("In %(later)s %(amount)s cost the same as in %(year)s.") % words
    prices = price_ratio(story.there.iso2, story.year, story.later)
    if prices is None or story.later == story.year:
        return [first]
    real = ratio / prices
    words |= {"place": in_place(story.there.place), "percent": _percent(real)}
    if real >= 2:
        second = _(
            "Shop prices moved too. All in all, %(amount)s bought %(times)s as much %(place)s in "
            "%(later)s as in %(year)s."
        ) % (words | {"times": times_text(ratio_text(real))})
    elif real >= Decimal("1.03"):
        second = (
            _(
                "Shop prices moved too. All in all, %(amount)s bought about %(percent)s more "
                "%(place)s in %(later)s than in %(year)s."
            )
            % words
        )
    elif real <= Decimal("0.97"):
        second = (
            _(
                "Shop prices moved too. All in all, %(amount)s bought about %(percent)s less "
                "%(place)s in %(later)s than in %(year)s."
            )
            % words
        )
    else:
        second = (
            _(
                "Shop prices moved just as far, so %(amount)s bought about the same %(place)s in both "
                "years."
            )
            % words
        )
    return [first, second]


def what_it_bought(country: MoneyCountry, year: int, value: Decimal) -> dict[str, str] | None:
    """A sum of that year in the prices of the latest one. A rate alone never says this.

    ``value`` is in the money people held that year.
    """

    prices = price_years(country.iso2)
    if value <= 0 or prices is None or year not in prices or year == prices.last:
        return None
    era = country.era(year)
    ratio = price_ratio(country.iso2, year, prices.last)
    if ratio is None:
        return None
    now = value_in_year(in_todays_money(value, era) * ratio, country, prices.last)
    text = _("In %(year)s %(then)s bought about as much %(in_place)s as %(now)s in %(last)s.") % {
        "year": year,
        "then": rate_text(value, era),
        "in_place": in_place(country.place),
        "now": estimate_text(now, country.current_era),
        "last": prices.last,
    }
    whole = rounded(value, minor_units=0 if value >= 20 else era.minor_units)
    return {"text": text, "url": trip_url(country.iso2, year, max(whole, Decimal(1)))}


def _two_places(story: RateStory) -> list[str]:
    lines = _against_the_latest(story)
    bought = what_it_bought(
        story.there, story.year, value_in_year(story.result, story.there, story.year)
    )
    return [*lines, bought["text"]] if bought else lines


def _against_the_latest(story: RateStory) -> list[str]:
    last = story.years.last
    if story.year == last:
        return []
    ratio = story.line[last] / story.result
    words = {
        "last": last,
        "figure": _in_money_of(story, story.line[last], last),
        "percent": _percent(ratio),
    }
    if ratio >= 2:
        text = _("At the rate of %(last)s the same sum is %(figure)s: %(times)s as much.")
        return [text % (words | {"times": times_text(ratio_text(ratio))})]
    if ratio >= Decimal("1.01"):
        text = _("At the rate of %(last)s the same sum is %(figure)s: %(percent)s more.")
    elif ratio <= Decimal("0.99"):
        text = _("At the rate of %(last)s the same sum is %(figure)s: %(percent)s less.")
    else:
        text = _("At the rate of %(last)s the same sum is almost the same: %(figure)s.")
    return [text % words]


def _both_roads(story: RateStory) -> list[str]:
    place = in_place(story.there.place)
    crossed = _in_money_of_rate(story, story.crossed, story.year)
    lines = [
        _(
            "At the border %(amount)s became %(crossed)s. What that bought %(place)s in %(year)s "
            "costs about %(result)s in %(later)s."
        )
        % {
            "amount": exact_text(story.amount, story.money),
            "crossed": crossed,
            "place": place,
            "year": story.year,
            "later": story.later,
            "result": _in_money_of(story, story.result, story.later),
        }
    ]
    if story.waited is not None:
        lines.append(
            _(
                "The other road: had the money kept pace with prices %(home)s and crossed the "
                "border in %(later)s, it would be about %(waited)s."
            )
            % {
                "home": in_place(story.home.place),
                "later": story.later,
                "waited": estimate_text(
                    value_in_year(story.waited, story.there, story.later),
                    story.there.era(story.later),
                ),
            }
        )
    return lines


def _in_money_of_rate(story: RateStory, value: Decimal, year: int) -> str:
    return rate_text(value_in_year(value, story.there, year), story.there.era(year))


def _steady(story: RateStory) -> str:
    """The years around this one in which the rate stood still, when there are enough of them."""

    if story.view == VIEW_BOTH:
        return ""
    value = story.result
    first = last = story.year
    while first - 1 in story.line and abs(story.line[first - 1] / value - 1) < Decimal("0.001"):
        first -= 1
    while last + 1 in story.line and abs(story.line[last + 1] / value - 1) < Decimal("0.001"):
        last += 1
    if last - first < 4:
        return ""
    return _("From %(first)s to %(last)s this rate was fixed and did not move.") % {
        "first": first,
        "last": last,
    }


def _notes(story: RateStory) -> list[str]:
    notes = [steady] if (steady := _steady(story)) else []
    for asked, given in ((story.asked_year, story.year), (story.asked_later, story.later)):
        if asked is not None:
            notes.append(
                _("There is no figure for %(asked)s, so this is %(given)s, the nearest year.")
                % {"asked": asked, "given": given}
            )
    era = story.home.era(story.year)
    if era.code != story.money.code:
        value = value_in_year(in_todays_money(story.amount, story.money), story.home, story.year)
        notes.append(
            _("In %(year)s people %(place)s paid in %(plural)s: %(amount)s counts as %(value)s.")
            % {
                "year": story.year,
                "place": in_place(story.home.place),
                "plural": local_text(era.plural),
                "amount": exact_text(story.amount, story.money),
                "value": rate_text(value, era),
            }
        )
    first = story.years.first
    for code in (story.home.iso2, story.there.iso2):
        if code in START_NOTES and rate_years(code, code).first == first:
            notes.append(str(START_NOTES[code]))
    return notes


def _highlights(story: RateStory) -> list[dict[str, object]]:
    found = story.highlights
    if found is None:
        return []
    side = "year" if story.view == VIEW_PLACES else "later"
    marks = [
        (_("The most"), found.most, _in_money_of(story, found.most.value, found.most.year)),
        (_("The least"), found.least, _in_money_of(story, found.least.value, found.least.year)),
    ]
    if found.jump is not None and not Decimal("0.97") < found.jump_ratio < Decimal("1.03"):
        ratio = found.jump_ratio
        change = (
            times_text(ratio_text(ratio))
            if ratio >= 3
            else (
                ("+" if ratio > 1 else "−") + _percent(ratio)  # noqa: RUF001
            )
        )
        marks.append((_("The biggest change in a year"), found.jump, change))
    return [
        {
            "label": label,
            "year": mark.year,
            "text": text,
            "url": _changed(story, **{side: mark.year}),
            "current": mark.year == getattr(story, side),
        }
        for label, mark, text in marks
    ]


def _steps(story: RateStory) -> list[dict[str, object]]:
    """The one or two year controls with their neighbours."""

    first, last = min(story.line), max(story.line)
    sides = [("year", _("Year") if story.view == VIEW_PLACES else _("First year"), story.year)]
    if story.view != VIEW_PLACES:
        sides.append(("later", _("Second year"), story.later))
    spans = {"year": story.years, "later": story.later_years}
    steps = []
    for name, label, year in sides:
        years = spans[name]
        steps.append(
            {
                "name": name,
                "label": label,
                "year": year,
                "min": first,
                "max": last,
                "previous": {"year": year - 1, "url": _changed(story, **{name: year - 1})}
                if year - 1 in years
                else None,
                "next": {"year": year + 1, "url": _changed(story, **{name: year + 1})}
                if year + 1 in years
                else None,
            }
        )
    return steps


def _plates(story: RateStory) -> list[dict[str, object]]:
    amount = exact_text(story.amount, story.money)
    result = _figure(story, story.year if story.view != VIEW_BOTH else story.later)
    if story.view == VIEW_TIMES:
        sides = [
            (story.there, story.year, "year", _("%(amount)s cost") % {"amount": amount}, result),
            (
                story.there,
                story.later,
                "later",
                _("%(amount)s cost") % {"amount": amount},
                _figure(story, story.later),
            ),
        ]
    else:
        both = story.view == VIEW_BOTH
        start = {
            "figure": amount,
            "also": _("%(crossed)s at the border")
            % {"crossed": _in_money_of_rate(story, story.crossed, story.year)}
            if both
            else "",
        }
        sides = [
            (story.home, story.year, "year", _("You start with"), start),
            (
                story.there,
                story.later if both else story.year,
                "later" if both else "year",
                _("Same shopping") if both else _("You get"),
                result,
            ),
        ]
    scenes = [place_scene(country.iso2, year) for country, year, *_rest in sides]
    if story.view == VIEW_TIMES and all(scene["modern_photo"] for scene in scenes):
        # Two years without a street of their own: at least two different views of the country.
        others = place_photos(story.there.iso2)[1:]
        if others:
            scenes[0] = {"scene": others[0].scene, "modern_photo": True}
    return [
        {
            "place": country.name,
            "country_code": country.iso2,
            "theme": country_theme_key(country.iso2),
            "year": year,
            "side": side,
            "role": role,
            **figure,
            **scene,
        }
        for (country, year, side, role, figure), scene in zip(sides, scenes, strict=True)
    ]


def _live_figures(story: RateStory) -> dict[str, object]:
    """Ready texts for every year, so a moving slider only looks them up."""

    texts = {
        year: [figure["figure"], figure["also"]]
        for year in sorted(story.line)
        if (figure := _figure(story, year))
    }
    if story.view == VIEW_BOTH:
        return {"later": texts}
    return {"year": texts} if story.view == VIEW_PLACES else {"year": texts, "later": texts}


def _live(story: RateStory) -> dict[str, object]:
    countries = {story.home.iso2, story.there.iso2}
    return _live_figures(story) | {
        "photos": {code: streets_over_years(code) for code in sorted(countries)}
    }


def build_rates_component(story: RateStory, *, daily_url: str = "") -> dict[str, object]:
    today = story.there.current_era
    crossed = _in_money_of_rate(story, story.crossed, story.year)
    lines = {VIEW_PLACES: _two_places, VIEW_TIMES: _then_and_later, VIEW_BOTH: _both_roads}
    plates = _plates(story)
    decades = sorted(
        {year for year in story.line if year % 5 == 0}
        | {story.year, story.later, min(story.line), max(story.line)} & set(story.line)
    )
    swappable = story.view == VIEW_PLACES or (
        story.view == VIEW_BOTH and price_years(story.home.iso2) is not None
    )
    return {
        "view": story.view,
        "tabs": _tabs(story),
        "question": VIEW_QUESTIONS[story.view],
        "home": story.home.name,
        "there": story.there.name,
        "there_place": story.there.place,
        "year": story.year,
        "later": story.later,
        "amount": exact_text(story.amount, story.money),
        "crossed": crossed,
        "result": plates[-1]["figure"],
        "plates": plates,
        "lines": lines[story.view](story),
        "notes": _notes(story),
        "highlights": _highlights(story),
        "steps": _steps(story),
        "charts": build_rate_line(story, label=lambda value: _tick_text(value, today)),
        "unit_text": _unit_text(story),
        "engraving_code": today.code,
        "table_title": crossed
        if story.view == VIEW_BOTH
        else exact_text(story.amount, story.money),
        "live": _live(story),
        "table": [
            {"year": year, "text": _in_money_of(story, story.line[year], year)} for year in decades
        ],
        "swap_url": _changed(story, home=story.there.iso2, there=story.home.iso2, money="")
        if swappable
        else "",
        "daily_url": daily_url,
        "time_machine_url": trip_url(story.there.iso2, story.year, Decimal(_plain_sum(story)))
        if (prices := price_years(story.there.iso2)) and story.year in prices
        else "",
        "url": _changed(story),
        "picture_url": _changed(story).replace(
            reverse("rates_through_time"), reverse("rates_through_time_picture"), 1
        ),
    }


def _unit_text(story: RateStory) -> str:
    """What the line counts in. Older money is recounted, never adjusted for prices."""

    plural = local_text(story.there.current_era.plural)
    old = [era for era in _money_choices(story.there) if era.code != story.there.current_era.code]
    if not any(era.first_year <= max(story.line) and era.covers(min(story.line)) for era in old):
        return _("Counted in %(plural)s.") % {"plural": plural}
    return _("Counted in %(plural)s; older money is recounted at the official changeover rate.") % {
        "plural": plural
    }


def _plain_sum(story: RateStory) -> Decimal:
    era = story.there.era(story.year)
    value = value_in_year(story.crossed, story.there, story.year)
    return max(rounded(value, minor_units=0 if value >= 20 else era.minor_units), Decimal(1))


def _tick_text(value: float, era: CurrencyEra) -> str:
    amount = Decimal(repr(value))
    return money_words(era.template, amount, number_text(amount))


def journey_components(current_url: str = "") -> list[dict[str, object]]:
    """Ready questions with their answers, each beside a street of one of its years."""

    cards = []
    for question, title in JOURNEYS:
        story = tell_rate_story(question)
        url = rates_url(question)
        plates = _plates(story)
        pictured = next((plate for plate in plates if not plate["modern_photo"]), plates[-1])
        cards.append(
            {
                "title": title,
                "years": f"{story.year}"
                if story.view == VIEW_PLACES
                else f"{story.year} → {story.later}",
                "from": plates[0]["figure"]
                if story.view != VIEW_TIMES
                else exact_text(story.amount, story.money),
                "to": f"{plates[0]['figure']} → {plates[1]['figure']}"
                if story.view == VIEW_TIMES
                else plates[1]["figure"],
                "scene": pictured["scene"],
                "modern_photo": pictured["modern_photo"],
                "url": url,
            }
        )
    return [card for card in cards if card["url"] != current_url]


def build_rates_picture(story: RateStory) -> SharePicture:
    plates = _plates(story)
    country, year = story.there, story.year if story.view == VIEW_PLACES else story.later
    photo = period_photo(country.iso2, year) or period_photo(story.home.iso2, story.year)
    profile = country_theme_profile(country.iso2)
    figures = [str(plate["figure"]) for plate in plates]
    amount = exact_text(story.amount, story.money)
    if story.view == VIEW_TIMES:
        title = _("What %(amount)s cost %(place)s") % {
            "amount": amount,
            "place": in_place(country.place),
        }
        lines = tuple(f"{plate['year']}: {plate['figure']}" for plate in plates)
    else:
        title = f"{local_name(story.home.name)}, {story.year}: {amount}"
        lines = tuple(
            _both_roads(story)[:1] if story.view == VIEW_BOTH else _against_the_latest(story)
        )
    return SharePicture(
        kicker=f"{local_name(country.name)}, {year}",
        title=title,
        figure=figures[-1],
        lines=lines,
        footnote=_("From average rates of each year. Cultural Currency Converter"),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=country.current_era.code,
        photo=photo_file(photo) if photo else None,
        photo_caption=f"{local_text(photo.place)}, {local_text(photo.dated)}. {photo.creator}, {photo.licence}"
        if photo
        else "",
    )
