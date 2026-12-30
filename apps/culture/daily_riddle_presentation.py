from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from apps.common.country_text import in_place
from apps.common.data_text import local_text, money_words
from apps.countries.theme_profiles import country_theme_key
from apps.culture.daily_riddle import FIRST_DAY, MAX_TRIES, Closeness, Riddle, Try
from apps.culture.time_machine import estimate_text, exact_text
from apps.culture.time_machine_presentation import factor_text, place_scene, trip_url

CLOSENESS_TEXT: Mapping[Closeness, str] = {
    Closeness.HIT: gettext_lazy("right"),
    Closeness.CLOSE: gettext_lazy("very close"),
    Closeness.WARM: gettext_lazy("warm"),
    Closeness.FAR: gettext_lazy("far"),
}
# The picture of a game that says nothing about the country, the year or the sum.
_MARKS = {
    Closeness.HIT: "\U0001f7e9",
    Closeness.CLOSE: "\U0001f7e8",
    Closeness.WARM: "\U0001f7e7",
    Closeness.FAR: "\u2b1c",
}


def riddle_url(riddle: Riddle, tries: tuple[Try, ...] = ()) -> str:
    query = {"day": riddle.day.isoformat()}
    if tries:
        query["tried"] = tried_text(tries)
    return f"{reverse('daily_riddle')}?{urlencode(query)}"


def tried_text(tries: tuple[Try, ...]) -> str:
    return "_".join(f"{one.amount:f}" for one in tries)


def riddle_question(riddle: Riddle) -> dict[str, object]:
    """The riddle without its answer, for its page and for the cards that lead to it."""

    trip = riddle.trip
    era, today = trip.era, trip.country.current_era
    given = exact_text(riddle.given, era if riddle.asks_for_today else today)
    asked = today if riddle.asks_for_today else era
    where = {"given": given, "in_place": in_place(trip.country.place), "year": trip.year}
    changed = era.code != today.code or era.units_per_current != 1
    return {
        "day": riddle.day.isoformat(),
        "date": date_format(riddle.day, "j E"),
        "country_name": trip.country.name,
        "country_code": trip.country.iso2,
        "theme": country_theme_key(trip.country.iso2),
        **place_scene(trip.country.iso2, trip.year),
        "year": trip.year,
        "amount": given,
        "asks_for_today": riddle.asks_for_today,
        "question": (
            _("Someone has %(given)s to spend %(in_place)s in %(year)s. How much is that today?")
            if riddle.asks_for_today
            else _("Shopping for %(given)s today. What did the same cost %(in_place)s in %(year)s?")
        )
        % where,
        "short_question": (
            _("%(given)s in your pocket. How much is that today?")
            if riddle.asks_for_today
            else _("Shopping for %(given)s today. What did it cost then?")
        )
        % where,
        # "€" or "old markkaa" beside the field, so nobody guesses in the wrong money.
        "url": reverse("daily_riddle"),
        "unit": money_words(asked.template, Decimal(5), "").strip(),
        "money_note": local_text(era.note) if changed else "",
    }


def _try_component(one: Try, riddle: Riddle) -> dict[str, object]:
    asked = riddle.trip.country.current_era if riddle.asks_for_today else riddle.trip.era
    hit = one.closeness is Closeness.HIT
    return {
        "amount": exact_text(one.amount, asked),
        "closeness": one.closeness.value,
        "word": CLOSENESS_TEXT[one.closeness],
        "way": "" if hit else _("It was more") if one.too_low else _("It was less"),
        "arrow": "" if hit else "↑" if one.too_low else "↓",
    }


def _result(riddle: Riddle, tries: tuple[Try, ...]) -> dict[str, object]:
    trip = riddle.trip
    asked = trip.country.current_era if riddle.asks_for_today else trip.era
    won = tries[-1].closeness is Closeness.HIT
    score = f"{len(tries) if won else 'X'}/{MAX_TRIES}"
    return {
        "won": won,
        "title": (
            ngettext("Right, on the first guess", "Right, in %(count)s guesses", len(tries))
            % {"count": len(tries)}
            if won
            else _("Not this time")
        ),
        "answer": estimate_text(riddle.answer, asked),
        "factor": factor_text(trip.price_factor),
        "marks": "".join(_MARKS[one.closeness] for one in tries),
        "score": score,
        "share_text": "\n".join(
            (
                _("Money riddle of %(date)s: %(score)s")
                % {"date": date_format(riddle.day, "j E"), "score": score},
                "".join(_MARKS[one.closeness] for one in tries),
            )
        ),
        "story_url": trip_url(trip.country.iso2, trip.year, riddle.given, direction=trip.direction),
    }


def build_riddle_component(
    riddle: Riddle, tries: tuple[Try, ...], *, is_today: bool
) -> dict[str, object]:
    done = len(tries) == MAX_TRIES or (bool(tries) and tries[-1].closeness is Closeness.HIT)
    left = MAX_TRIES - len(tries)
    before = riddle.day - timedelta(days=1)
    return riddle_question(riddle) | {
        "is_today": is_today,
        "tries": [_try_component(one, riddle) for one in tries],
        "tried": tried_text(tries),
        "left": left,
        "left_text": ngettext("%(count)s guess left", "%(count)s guesses left", left)
        % {"count": left},
        "result": _result(riddle, tries) if done else None,
        "share_path": riddle_url(riddle),
        "before_url": f"{reverse('daily_riddle')}?{urlencode({'day': before.isoformat()})}"
        if before >= FIRST_DAY
        else "",
    }


def parse_tried(text: str) -> tuple[Decimal, ...] | None:
    """The earlier guesses from the address, or nothing when somebody rewrote it."""

    parts = [part for part in text.split("_") if part]
    if len(text) > 80 or any(
        not part.replace(".", "", 1).isdigit() or not part.isascii() for part in parts
    ):
        return None
    guesses = tuple(Decimal(part) for part in parts)
    return guesses if all(guess > 0 for guess in guesses) else None
