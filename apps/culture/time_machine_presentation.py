from __future__ import annotations

from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.common.country_text import country_in_sentence, in_place
from apps.common.counts import times_text
from apps.common.data_text import local_text
from apps.countries.scene_presentation import country_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.forms import TimeMachineForm
from apps.culture.money_history import MONEY_COUNTRIES, CurrencyEra, MoneyCountry
from apps.culture.past_thing import PastThing, past_thing_component
from apps.culture.period_photos import PERIOD_PHOTOS, period_photo_component
from apps.culture.time_machine import (
    DIRECTION_NOW,
    DIRECTION_THEN,
    BurgerView,
    DailyTrip,
    JourneyView,
    TimeTrip,
    build_burger_view,
    build_income_view,
    build_journey,
    build_trip,
    estimate_text,
    exact_text,
    first_burger_year,
    friend_trip,
    income_time_text,
    journey_years,
    ratio_text,
    sample_amount,
    shilling_text,
    year_change,
    year_range,
)
from apps.culture.time_machine_chart import amount_in_year, build_price_line, decade_stops

# Years that show a turning point in money itself; each is explained by its currency era.
FEATURED_STOPS = (
    ("PL", 1994, 1_000_000, gettext_lazy("The last year of four extra zeros")),
    ("FI", 1962, 1_000, gettext_lazy("The last year of the old markka")),
    ("JP", 1974, 1_000, gettext_lazy("Prices jump by almost a quarter in one year")),
    ("GB", 1970, 5, gettext_lazy("The last full year of shillings")),
    ("FR", 1960, 100, gettext_lazy("Four decades before the euro")),
    ("AU", 1965, 10, gettext_lazy("The last year of the pound")),
)

# A year most travellers have heard stories about, inside every country's record.
_LOOK_BACK_YEAR = 1980


def trip_url(
    country: str,
    year: int,
    amount: Decimal | int,
    *,
    direction: str = DIRECTION_THEN,
    to: str = "",
    guess: int | None = None,
    ask: bool = False,
) -> str:
    text = f"{Decimal(amount).normalize():f}"
    query: dict[str, object] = {"country": country, "year": year, "amount": text}
    if direction != DIRECTION_THEN:
        query["direction"] = direction
    if to:
        query["to"] = to
    if guess is not None:
        query["guess"] = guess
    if ask:
        query["ask"] = 1
    return f"{reverse('time_machine')}?{urlencode(query)}"


def thing_url(country: str, year: int, *, thing: str, city: str = "", to: str = "") -> str:
    """One thing in one year. The page finds the sum itself, because each year has its own."""

    query = {"country": country, "year": year, "thing": thing, "city": city, "to": to}
    kept = {key: value for key, value in query.items() if value}
    return f"{reverse('time_machine')}?{urlencode(kept)}"


def place_scene(country: str, year: int) -> dict[str, object]:
    """A street of those years when one is on file, otherwise the landmark as it looks today."""

    period = period_photo_component(country, year)
    return {"scene": period or country_scene_component(country), "modern_photo": period is None}


def streets_over_years(country: str) -> list[dict[str, object]]:
    """The streets on file for a country with their years. The last one is the place today."""

    streets: list[dict[str, object]] = []
    for photo in PERIOD_PHOTOS:
        if photo.country_code != country:
            continue
        scene = period_photo_component(country, photo.first_year)
        if scene is not None:
            credit = f"{scene['landmark']}: {scene['author_line']}"
            streets.append(
                {**scene, "credit": credit, "first": photo.first_year, "last": photo.last_year}
            )
    today = country_scene_component(country)
    if today is not None:
        streets.append({**today, "landmark": f"{_('Today:')} {today['landmark']}"})
    return streets


def default_destination(home: str) -> str:
    return "US" if home == "JP" else "JP"


def birth_year_component(home: str, *, seen: str) -> dict[str, object]:
    """A short way in for the year someone was born, beside a street of their own country.

    ``seen`` is the country already pictured on the same page.
    """

    country = home if home in MONEY_COUNTRIES else "FI"
    pictured = [photo for photo in PERIOD_PHOTOS if photo.country_code != seen]
    photo = next((photo for photo in pictured if photo.country_code == country), pictured[0])
    form = TimeMachineForm(initial={"country": country}, auto_id="birth-year-%s")
    form.fields["year"].widget.attrs["placeholder"] = "1985"
    return {
        "form": form,
        "scene": period_photo_component(photo.country_code, photo.first_year),
    }


def friend_question_component(trip: TimeTrip) -> dict[str, object] | None:
    """Any trip turned back into its question, for a link someone sends to a friend."""

    question = None if trip.direction == DIRECTION_NOW else friend_trip(trip)
    return None if question is None else _question_component(question)


def _question_component(trip: DailyTrip) -> dict[str, object]:
    era = trip.country.era(trip.year)
    today = trip.country.current_era
    return {
        "country_name": trip.country.name,
        "place": trip.country.place,
        "country_code": trip.country.iso2,
        "theme": country_theme_key(trip.country.iso2),
        **place_scene(trip.country.iso2, trip.year),
        "year": trip.year,
        "amount": exact_text(trip.amount, era),
        "options": [
            {
                "text": exact_text(Decimal(option), today),
                "url": trip_url(trip.country.iso2, trip.year, trip.amount, guess=option),
            }
            for option in trip.options
        ],
        "url": trip_url(trip.country.iso2, trip.year, trip.amount),
    }


def featured_stop_components() -> list[dict[str, object]]:
    stops = []
    for iso2, year, amount, teaser in FEATURED_STOPS:
        country = MONEY_COUNTRIES[iso2]
        trip = build_trip(country, year=year, amount=Decimal(amount), direction=DIRECTION_THEN)
        stops.append(
            {
                "place": country.name,
                "year": year,
                "teaser": teaser,
                "then": exact_text(trip.amount_then, trip.era),
                "now": estimate_text(trip.amount_now, country.current_era),
                "url": trip_url(iso2, year, amount),
            }
        )
    return stops


def build_trip_component(
    trip: TimeTrip,
    *,
    to: str,
    guess: int | None,
    thing: PastThing | None = None,
    own_sum: bool = True,
) -> dict[str, object]:
    country, era, today_era = trip.country, trip.era, trip.country.current_era
    from_now = trip.direction == DIRECTION_NOW
    then_text = (estimate_text if from_now else exact_text)(trip.amount_then, era)
    now_text = (exact_text if from_now else estimate_text)(trip.amount_now, today_era)
    destination = to or default_destination(country.iso2)
    amount = trip.amount_now if from_now else trip.amount_then

    def link(year: int) -> str:
        if thing is not None and not own_sum:
            return thing_url(country.iso2, year, thing=thing.key, city=thing.city, to=to)
        # Money that kept its unit keeps the typed sum; a new currency gets its own worth.
        value = amount if from_now or country.era(year).code == era.code else None
        if value is None:
            value = sample_amount(country, year)
        return trip_url(country.iso2, year, value, direction=trip.direction, to=to)

    first, last = year_range(country.iso2)
    return {
        "country_name": country.name,
        "place": country.place,
        "country_code": country.iso2,
        "theme": country_theme_key(country.iso2),
        **place_scene(country.iso2, trip.year),
        "year": trip.year,
        "today_year": trip.today_year,
        "from_now": from_now,
        "thing": thing and past_thing_component(thing, country.iso2, trip.year, own_sum=own_sum),
        "start": now_text if from_now else then_text,
        "result": then_text if from_now else now_text,
        "then": then_text,
        "now": now_text,
        "factor": factor_text(trip.price_factor),
        "that_year": _that_year(country, trip.year),
        "guess": _guess(trip, guess),
        "previous": {"year": trip.year - 1, "url": link(trip.year - 1)}
        if trip.year > first
        else None,
        "next": {"year": trip.year + 1, "url": link(trip.year + 1)} if trip.year < last else None,
        "stops": [
            {"year": year, "url": link(year), "current": year == trip.year}
            for year in decade_stops(trip)
        ],
        "charts": [
            chart | {"slots": [slot | {"url": link(slot["year"])} for slot in chart["slots"]]}
            for chart in build_price_line(trip)
        ],
        "today_money": local_text(today_era.plural),
        "marker_text": estimate_text(trip.amount_now / trip.price_factor, today_era),
        "table": [
            {"year": year, "price": estimate_text(amount_in_year(trip, year), country.era(year))}
            for year in [*decade_stops(trip), trip.today_year]
        ],
        "money": _money(country, trip.year, era, trip.amount_then),
        "caution": local_text(country.caution) if trip.year < country.caution_before else "",
        "burger": _burger(trip),
        "yardstick": _yardstick(trip),
        "income": _income(trip),
        "share": _share(trip),
        "journey": _journey(trip, MONEY_COUNTRIES[destination], chosen=bool(to)),
        "elsewhere": _elsewhere(country, trip.year),
        "convert_url": f"{reverse('converter')}?"
        + urlencode(
            {
                "load": "1",
                "destination_country": country.iso2,
                "destination_currency": today_era.code,
            }
        ),
        "guide_url": reverse("country_money_profile", args=[country.iso2]),
    }


def factor_text(factor: Decimal) -> str:
    if factor < Decimal("1.05"):
        return _("Prices are about the same as they were then.")
    if factor < 2:
        return _("Prices have gone up about %(f)s%% since then.") % {
            "f": f"{(factor - 1) * 100:.0f}"
        }
    times = ratio_text(factor)
    if times == "2":
        return _("Prices are about twice what they were.")
    return _("Prices are about %(times)s what they were.") % {"times": times_text(times)}


def _that_year(country: MoneyCountry, year: int) -> str:
    change = year_change(country.iso2, year)
    if change is None:
        return ""
    percent = abs(change.percent)
    if percent < Decimal("0.5"):
        return _("In %(year)s prices hardly moved.") % {"year": year}
    amount = f"{ratio_text(percent)}%"
    if change.percent < 0:
        return _("In %(year)s prices fell by %(amount)s.") % {"year": year, "amount": amount}
    text = _("In %(year)s alone prices rose by %(amount)s") % {"year": year, "amount": amount}
    return (
        _("%(text)s, the steepest year in this record.") % {"text": text}
        if change.steepest
        else f"{text}."
    )


def _share(trip: TimeTrip) -> dict[str, str] | None:
    """The question without its answer, so a friend can guess first."""

    question = None if trip.direction == DIRECTION_NOW else friend_trip(trip)
    if question is None:
        return None
    amount = exact_text(question.amount, trip.era)
    return {
        "url": trip_url(trip.country.iso2, trip.year, question.amount, ask=True),
        "title": _("%(amount)s %(place)s, %(year)s")
        % {"amount": amount, "place": in_place(trip.country.place), "year": trip.year},
        "text": _("%(amount)s %(place)s in %(year)s: what is that worth today?")
        % {"amount": amount, "place": in_place(trip.country.place), "year": trip.year},
    }


def _income(trip: TimeTrip) -> dict[str, str] | None:
    view = build_income_view(trip)
    if view is None:
        return None
    if view.weight > Decimal("1.15"):
        insight = _("The same shopping took about %(times)s as much income then.") % {
            "times": times_text(ratio_text(view.weight))
        }
    elif view.weight < Decimal("0.87"):
        insight = _("The same shopping took about %(f)s%% less income then.") % {
            "f": f"{(1 - view.weight) * 100:.0f}"
        }
    else:
        insight = _("The same shopping took about the same share of income then.")
    return {
        "then": _("%(then)s’s income per person") % {"then": then}  # noqa: RUF001
        if (then := income_time_text(view.days_then)) and view.days_then < Decimal("0.95")
        else _("%(then)s of income per person") % {"then": then},
        "now": income_time_text(view.days_now),
        "per_day_then": estimate_text(view.per_day_then, trip.era),
        "per_day_now": estimate_text(view.per_day_now, trip.country.current_era),
        "insight": insight,
    }


def _guess(trip: TimeTrip, guess: int | None) -> dict[str, object] | None:
    if guess is None or trip.direction == DIRECTION_NOW:
        return None
    # The offered answer is rounded, so being within a tenth of the estimate is being right.
    right = abs(Decimal(guess) - trip.amount_now) <= max(trip.amount_now / 10, Decimal("0.5"))
    if right:
        verdict = _("You got it.")
    elif guess < trip.amount_now:
        verdict = _("It was worth more than you thought.")
    else:
        verdict = _("It was worth less than you thought.")
    return {
        "text": exact_text(Decimal(guess), trip.country.current_era),
        "verdict": verdict,
        "right": right,
    }


def _unchanged_note(country: MoneyCountry, era: CurrencyEra) -> str:
    if era.first_year == year_range(country.iso2)[0]:
        return _("%(place)s has paid in %(plural)s for as long as this record runs.") % {
            "place": capfirst(country_in_sentence(country.name)),
            "plural": local_text(era.plural),
        }
    return _("People %(place)s have paid with the %(name)s since %(first_year)s.") % {
        "place": in_place(country.place),
        "name": local_text(era.name),
        "first_year": era.first_year,
    }


def _money(
    country: MoneyCountry, year: int, era: CurrencyEra, amount_then: Decimal
) -> dict[str, object]:
    return {
        "plural": local_text(era.plural),
        "changed": bool(era.note),
        "note": local_text(era.note) or _unchanged_note(country, era),
        "source_label": era.source_label,
        "source_url": era.source_url,
        "spelled": shilling_text(amount_then) if era.shillings else "",
        "eras": [
            {
                "name": local_text(item.name),
                "years": f"{item.first_year}–{item.last_year or _('today')}",
                "current": item is era,
            }
            for item in country.eras
        ]
        if len({item.name for item in country.eras}) > 1
        else [],
    }


def _count_text(count: Decimal) -> str:
    if count < Decimal("0.95"):
        return _("less than one")
    if count < 10:
        return _("about %(f)s") % {"f": ratio_text(count)}
    return _("about %(f)s") % {"f": ratio_text(count) if count < 100 else f"{count:.0f}"}


def _yardstick(trip: TimeTrip) -> dict[str, str]:
    """A round sum of today's shopping at the prices of that year."""

    today = trip.country.current_era
    basket = Decimal(today.sample_amount)
    then = basket / trip.price_factor * trip.era.units_per_current
    return {"now": exact_text(basket, today), "then": estimate_text(then, trip.era)}


def _burger(trip: TimeTrip) -> dict[str, object]:
    first = first_burger_year(trip.country.iso2)
    view: BurgerView | None = build_burger_view(trip)
    if view is None:
        amount = sample_amount(trip.country, first) if first else Decimal(0)
        return {
            "available": False,
            "first_year": first,
            "url": trip_url(trip.country.iso2, first, amount) if first else "",
        }
    ratio = view.then_count / view.now_count
    if ratio > Decimal("1.08"):
        insight = _("Burger prices rose faster than shop prices overall.")
    elif ratio < Decimal("0.93"):
        insight = _("Burger prices rose more slowly than shop prices overall.")
    else:
        insight = _("Burger prices kept pace with shop prices overall.")
    return {
        "available": True,
        "then_price": exact_text(view.then.price, trip.era),
        "now_price": exact_text(view.now.price, trip.country.current_era),
        "then_count": _count_text(view.then_count),
        "now_count": _count_text(view.now_count),
        "insight": insight,
        "euro_area": view.then.euro_area_average or view.now.euro_area_average,
        "then_month": date_format(date.fromisoformat(view.then.observed_on), "F Y"),
        "now_month": date_format(date.fromisoformat(view.now.observed_on), "F Y"),
    }


def reach_text(reach: Decimal) -> str:
    """How far the same money went across the border then, compared with today."""

    if reach >= 2:
        return _("It went about %(times)s as far there as it would today.") % {
            "times": times_text(ratio_text(reach))
        }
    if reach > Decimal("1.05"):
        return _("It bought about %(f)s%% more there than it would today.") % {
            "f": f"{(reach - 1) * 100:.0f}"
        }
    if reach < Decimal("0.95"):
        return _("It bought about %(f)s%% less there than it would today.") % {
            "f": f"{(1 - reach) * 100:.0f}"
        }
    return _("It went about as far there as it would today.")


def _journey(trip: TimeTrip, there: MoneyCountry, *, chosen: bool) -> dict[str, object] | None:
    if there.iso2 == trip.country.iso2:
        there = MONEY_COUNTRIES[default_destination(trip.country.iso2)]
    view: JourneyView | None = build_journey(trip, there)
    if view is None:
        years = journey_years(trip.country.iso2, there.iso2)
        if years is None:
            # Say so only to someone who asked for this pair; otherwise there is nothing to show.
            return {"available": False, "country_name": there.name} if chosen else None
        amount = sample_amount(trip.country, years[0])
        return {
            "available": False,
            "country_name": there.name,
            "first_year": years[0],
            "url": trip_url(trip.country.iso2, years[0], amount, to=there.iso2),
        }
    today_era = there.current_era
    return {
        "available": True,
        "country_name": there.name,
        "place": there.place,
        "exchanged_then": estimate_text(view.exchanged_then, view.era),
        "worth_today": estimate_text(view.exchanged_then_today, today_era),
        "today_year": view.today_year,
        "home_today": estimate_text(view.home_today, trip.country.current_era),
        "exchanged_today": estimate_text(view.exchanged_today, today_era),
        "insight": reach_text(view.reach),
    }


def _elsewhere(home: MoneyCountry, year: int) -> list[dict[str, object]]:
    places = []
    for country in MONEY_COUNTRIES.values():
        first, last = year_range(country.iso2)
        if country is home or not first <= year <= last:
            continue
        trip = build_trip(
            country,
            year=year,
            amount=sample_amount(country, year),
            direction=DIRECTION_THEN,
        )
        places.append(
            {
                "name": country.name,
                "amount": exact_text(trip.amount_then, trip.era),
                "today": estimate_text(trip.amount_now, country.current_era),
                "url": trip_url(country.iso2, year, trip.amount_then),
            }
        )
    return places


def conversion_time_link(
    *, country_code: str, currency_code: str, amount: Decimal, year: int | None
) -> dict[str, str] | None:
    """Carry a finished conversion into the time machine: its own year, or a look back from today."""

    country = MONEY_COUNTRIES.get(country_code)
    if country is None or amount <= 0:
        return None
    first, last = year_range(country.iso2)
    then = _look_back_year(country) if year is None else year
    if not first <= then <= last:
        return None
    if year is None:
        era, direction = country.current_era, DIRECTION_NOW
        label = _("What was %(exact_text)s worth %(place)s in %(then)s?") % {
            "exact_text": exact_text(amount, era),
            "place": in_place(country.place),
            "then": then,
        }
    else:
        era, direction = country.era(then), DIRECTION_THEN
        label = _("What is %(exact_text)s from %(then)s worth %(place)s today?") % {
            "exact_text": exact_text(amount, era),
            "then": then,
            "place": in_place(country.place),
        }
    if era.code != currency_code or amount != amount.quantize(Decimal(1).scaleb(-era.minor_units)):
        return None
    return {"label": label, "href": trip_url(country.iso2, then, amount, direction=direction)}


def _look_back_year(country: MoneyCountry) -> int:
    """A familiar distance back, or the first year we hold where the record starts later."""
    return max(_LOOK_BACK_YEAR, year_range(country.iso2)[0])


def country_year_link(country_code: str, year: int) -> dict[str, str] | None:
    """A year of a country we hold prices for, with a sum people carried then."""

    country = MONEY_COUNTRIES.get(country_code)
    if country is None:
        return None
    first, last = year_range(country.iso2)
    if not first <= year <= last:
        return None
    amount = sample_amount(country, year)
    return {
        "href": trip_url(country.iso2, year, amount),
        "label": _("What was %(sum)s worth %(place)s in %(year)s?")
        % {
            "sum": exact_text(amount, country.era(year)),
            "place": in_place(country.place),
            "year": year,
        },
    }


def country_time_link(country_code: str) -> dict[str, str | int] | None:
    country = MONEY_COUNTRIES.get(country_code)
    if country is None:
        return None
    year = _look_back_year(country)
    return {"href": trip_url(country.iso2, year, sample_amount(country, year)), "year": year}


def currency_time_link(country_code: str, currency_code: str) -> dict[str, str | int] | None:
    """A round sum of this money in a year when people of this country really carried it."""

    country = MONEY_COUNTRIES.get(country_code)
    if country is None:
        return None
    era = next((era for era in reversed(country.eras) if era.code == currency_code), None)
    if era is None:
        return None
    first, last = year_range(country.iso2)
    first = max(first, era.first_year)
    last = last if era.last_year is None else min(last, era.last_year)
    if first > last:
        return None
    year = min(max(_LOOK_BACK_YEAR, first), last)
    return {
        "href": trip_url(country.iso2, year, era.sample_amount),
        "year": year,
        "amount": exact_text(Decimal(era.sample_amount), era),
        "place": country.place,
    }
