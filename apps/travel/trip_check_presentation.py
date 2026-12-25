"""Words and figures of the check before a trip. Changes lead, the rest folds into one line."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import ROUND_DOWN, Decimal

from django.db import DatabaseError
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from apps.common.country_text import local_name, with_article
from apps.common.counts import join_words, local_prices_text, starts_text
from apps.common.data_text import local_text
from apps.common.number_text import group_thousands
from apps.countries.theme_profiles import country_theme_key
from apps.culture.daily_allowance import CURRENCY as ALLOWANCE_CURRENCY
from apps.culture.daily_allowance import daily_allowance
from apps.culture.models import CulturalProfile
from apps.culture.price_list import build_price_groups
from apps.culture.provenance import is_valid_provenance_url
from apps.exchange.city_prices import PricedCity, city_for_country, place_prices, priced_cities
from apps.exchange.enough import VISITOR_DAY, is_it_enough
from apps.exchange.enough_presentation import (
    LEVEL_NOTES,
    YARD_WORDS,
    day_items_text,
    enough_url,
    level_text,
    yard_basis,
    yard_note,
)
from apps.exchange.usual_day import MoneyRange
from apps.exchange.usual_day_presentation import range_text
from apps.exchange.yardsticks import answer_by_yardsticks
from apps.travel.models import SavedScenario, SavedScenarioKind
from apps.travel.offline_snapshot import build_offline_snapshot_revision
from apps.travel.scenario_schedule import TripSchedule, TripScheduleState, evaluate_trip_schedule
from apps.travel.trip_check import (
    DayMoney,
    PriceReview,
    RateReview,
    day_money,
    review_prices,
    review_rate,
)
from apps.travel.trip_cover import cover_place, travel_dates_text
from apps.travel.trip_holidays import build_trip_holidays

type Component = dict[str, object]

_NUMBER_WORDS = (
    gettext_lazy("Nothing changed"),
    gettext_lazy("One thing changed"),
    gettext_lazy("Two things changed"),
    gettext_lazy("Three things changed"),
    gettext_lazy("Four things changed"),
)


def _day(value: date) -> str:
    return date_format(value, "SHORT_DATE_FORMAT")


def _amount(value: Decimal, minor_units: int) -> str:
    whole = value == value.to_integral_value()
    return group_thousands(f"{value:.{0 if whole else minor_units}f}")


def _span(low: Decimal, high: Decimal | None, code: str, minor_units: int) -> str:
    # Both ends show the same number of decimals, so 3.00 stands beside 5.70.
    high = high if high is not None else low
    places = 0 if low % 1 == 0 and high % 1 == 0 else minor_units
    first, last = (group_thousands(f"{value:.{places}f}") for value in (low, high))
    return f"{first} {code}" if first == last else f"{first}\u2013{last} {code}"


def _allowance_there(
    scenario: SavedScenario, city: PricedCity, rate: RateReview | None, *, as_of: date
) -> Decimal | None:
    """The official daily sum, only when this trip already holds the rate it needs."""

    allowance = daily_allowance(city.city.country.iso2, city.city.slug, as_of=as_of)
    if allowance is None:
        return None
    if scenario.destination_currency.code == ALLOWANCE_CURRENCY:
        return allowance.amount
    if scenario.source_currency.code != ALLOWANCE_CURRENCY or rate is None:
        return None
    latest = rate.latest
    if not latest.input_amount or not latest.output_amount:
        return None
    return allowance.amount * latest.output_amount / latest.input_amount


def _enough(
    scenario: SavedScenario, day: DayMoney | None, rate: RateReview | None, *, as_of: date
) -> Component | None:
    """Whether the money left covers a visitor's day in the city of the trip."""

    country, there = scenario.destination_country, scenario.destination_currency
    if day is None or country is None:
        return None
    cities = priced_cities(as_of=as_of)
    city = cities.get(
        f"{country.iso2}:{scenario.destination_city.slug}"
        if scenario.destination_city is not None
        else city_for_country(cities, country.iso2)
    )
    if city is None or city.currency.code != there.code:
        return None
    prices = place_prices(city, as_of=as_of)
    answer = is_it_enough(
        day.total,
        days=day.days,
        people=day.travelers,
        day=VISITOR_DAY,
        prices=prices,
    )
    found: Component
    if answer.level is not None:
        found = {
            "level": answer.level.value,
            "word": level_text(answer.level),
            "note": LEVEL_NOTES[answer.level],
        }
    else:
        yard = answer_by_yardsticks(
            day.total,
            days=day.days,
            people=day.travelers,
            cost=answer.cost,
            prices=prices,
            allowance=_allowance_there(scenario, city, rate, as_of=as_of),
        )
        if yard is None:
            return None
        simple, work_trip = (
            range_text(MoneyRange(mark, mark), there.code, minor_units=there.minor_units)
            for mark in (yard.simple, yard.work_trip)
        )
        found = {
            "level": yard.level.value,
            "word": YARD_WORDS[yard.level],
            "note": yard_note(yard, VISITOR_DAY),
            "basis": yard_basis(simple, work_trip),
        }
    return {
        **found,
        "city": city.city.name,
        "day": day_items_text(VISITOR_DAY),
        "cost": range_text(answer.cost.total, there.code, minor_units=there.minor_units),
        "url": enough_url(
            amount=day.total.quantize(Decimal(1).scaleb(-there.minor_units), ROUND_DOWN),
            currency_code=there.code,
            there=city.token,
            days=day.days,
            people=day.travelers,
        ),
    }


def _rate_change(scenario: SavedScenario, rate: RateReview) -> Component:
    comparison = rate.comparison
    assert comparison is not None
    there, home = scenario.destination_currency, scenario.source_currency
    difference = comparison.output_amount_difference
    percent = comparison.rate_difference_percent
    return {
        "kind": "rate",
        "title": _("%(amount)s %(code)s is now")
        % {"amount": _amount(rate.latest.input_amount, home.minor_units), "code": home.code},
        "now": f"{_amount(rate.latest.output_amount, there.minor_units)} {there.code}",
        "note": (
            (
                _("%(amount)s %(code)s more than when you saved it (%(sign)s%(percent)s%%).")
                if difference > 0
                else _("%(amount)s %(code)s less than when you saved it (%(sign)s%(percent)s%%).")
            )
            % {
                "amount": _amount(abs(difference), there.minor_units),
                "code": there.code,
                "sign": "+" if percent > 0 else "\u2212",
                "percent": abs(percent),
            }
        ),
        "meta": (
            (_("Rate of %(day)s.") % {"day": _day(rate.latest.effective_date)})
            + (
                _(" Your budget keeps the rate you saved.")
                if scenario.kind == SavedScenarioKind.BUDGET
                else ""
            )
        ),
        "source_name": "",
        "source_url": "",
    }


def _price_changes(prices: PriceReview) -> list[Component]:
    return [
        {
            "kind": "price",
            "title": item.now.label,
            "now": _span(
                item.now.amount_low,
                item.now.amount_high,
                item.now.currency_code,
                item.now.currency_minor_units,
            ),
            "note": _("It was %(price)s when you saved the trip.")
            % {
                "price": _span(
                    item.before_low,
                    item.before_high,
                    item.now.currency_code,
                    item.now.currency_minor_units,
                )
            },
            "meta": _("%(scope_label)s, seen %(day)s.")
            % {"scope_label": local_name(item.now.scope_label), "day": _day(item.now.observed_at)},
            "source_name": item.now.source_name,
            "source_url": item.now.source_url,
        }
        for item in prices.changed
    ]


def _same_rate_text(rate: RateReview) -> str:
    comparison = rate.comparison
    if comparison is None or not comparison.changed:
        return _("the exchange rate")
    text = (
        _("the exchange rate (%(percent)s%% higher)")
        if comparison.rate_difference > 0
        else _("the exchange rate (%(percent)s%% lower)")
    )
    percent = abs(comparison.rate_difference_percent)
    # The rate is kept with one decimal of change, and a tiny one would read as 0.0%.
    return text % {"percent": percent} if percent else _("almost the same exchange rate")


def _payment(scenario: SavedScenario) -> Component | None:
    profile = CulturalProfile.objects.filter(
        country=scenario.destination_country, is_published=True, verified_at__isnull=False
    ).first()
    if (
        profile is None
        or profile.verified_at is None
        or not is_valid_provenance_url(profile.source_url)
    ):
        return None
    tips = [
        {"label": label, "text": text.strip()}
        for label, text in (
            (_("Cards"), local_text(profile.payment_customs)),
            (_("Cash"), local_text(profile.cash_usage)),
            (_("Tipping"), local_text(profile.tipping)),
            (_("Cash machines"), local_text(profile.atm_notes)),
        )
        if text.strip()
    ][:2]
    if not tips:
        return None
    return {
        "tips": tips,
        "meta": _("Checked %(day)s") % {"day": _day(profile.verified_at.date())},
        "source_name": profile.source_name,
        "source_url": profile.source_url,
    }


def _headline(
    *,
    schedule: TripSchedule,
    changes: int,
    rate: RateReview | None,
    unknown: bool,
    all_compared: bool,
) -> str:
    if schedule.state is TripScheduleState.ENDED:
        return _("This trip has ended")
    if changes:
        if changes < len(_NUMBER_WORDS):
            return str(_NUMBER_WORDS[changes])
        return ngettext("%(changes)s thing changed", "%(changes)s things changed", changes) % {
            "changes": changes
        }
    if unknown:
        return _("We could not check everything")
    if rate is not None and rate.needs_check:
        return _("One thing to check: the rate")
    # A price first checked after the trip was saved has nothing to be compared with.
    return _("Nothing has changed") if all_compared else _("No changes we know of")


def _timing(schedule: TripSchedule) -> str:
    match schedule.state:
        case TripScheduleState.UPCOMING:
            days = schedule.days_until_start or 0
            return starts_text(days)
        case TripScheduleState.ACTIVE:
            return _("Your trip is on")
        case TripScheduleState.STARTED:
            return _("Your trip has started")
        case TripScheduleState.ENDED:
            return _("Welcome back")
        case _:
            return _("Dates not set")


def build_trip_check(
    scenario: SavedScenario, *, as_of: date, on_error: Callable[[str, Exception], None]
) -> Component:
    """Every part is read on its own, so one that fails is named and hides nothing else."""

    country = scenario.destination_country
    assert country is not None
    missing: list[str] = []

    def part[T](name: str, read: Callable[[], T]) -> T | None:
        try:
            return read()
        except (DatabaseError, ArithmeticError, ValueError) as exc:
            on_error(name, exc)
            missing.append(name)
            return None

    schedule = evaluate_trip_schedule(
        start_date=scenario.travel_start_date, end_date=scenario.travel_end_date, as_of=as_of
    )
    ended = schedule.state is TripScheduleState.ENDED
    same_currency = scenario.source_currency_id == scenario.destination_currency_id
    there = scenario.destination_currency
    is_budget = scenario.kind == SavedScenarioKind.BUDGET

    rate = part(
        _("the exchange rate"), lambda: review_rate(scenario.observations.all(), as_of=as_of)
    )
    prices = part(
        _("local prices"),
        lambda: review_prices(
            country=country,
            city=scenario.destination_city,
            currency_code=there.code,
            saved_at=scenario.created_at,
            as_of=as_of,
        ),
    )
    holidays = part(_("holidays"), lambda: build_trip_holidays(scenario, as_of=as_of))
    payment = part(_("payment advice"), lambda: _payment(scenario))
    day = part(
        _("money for a day"),
        lambda: day_money(
            scenario,
            rate,
            spent=sum((entry.amount for entry in scenario.spend_entries.all()), Decimal(0)),
            as_of=as_of,
        ),
    )

    enough = part(
        _("whether the money is enough"), lambda: _enough(scenario, day, rate, as_of=as_of)
    )

    exchanged_rate = None if same_currency else rate
    changes: list[Component] = []
    same: list[str] = []
    if exchanged_rate is not None:
        if exchanged_rate.moved:
            changes.append(_rate_change(scenario, exchanged_rate))
        elif not exchanged_rate.needs_check:
            same.append(_same_rate_text(exchanged_rate))
    if prices is not None:
        changes.extend(_price_changes(prices))
        if prices.same_count:
            same.append(local_prices_text(prices.same_count))

    offline_revision = ""
    if is_budget and rate is not None and not ended:
        offline_revision = (
            part(_("the offline copy"), lambda: build_offline_snapshot_revision(scenario)) or ""
        )
    place = cover_place(scenario)
    return {
        "scenario": scenario,
        "theme": country_theme_key(country.iso2),
        "country_code": country.iso2,
        "currency": there.code,
        "place": place,
        "place_short": (
            scenario.destination_city.name
            if scenario.destination_city is not None
            else with_article(country.name)
        ),
        "scene": scenario.cover_scene,
        "timing": _timing(schedule),
        "dates": travel_dates_text(scenario.travel_start_date, scenario.travel_end_date),
        "ended": ended,
        "headline": _headline(
            schedule=schedule,
            changes=len(changes),
            rate=exchanged_rate,
            unknown=bool(missing),
            all_compared=bool(same) and not (prices is not None and prices.added),
        ),
        "saved_on": _day(scenario.created_at.date()),
        "changes": changes,
        "same_text": join_words(same),
        "missing_text": join_words(list(dict.fromkeys(missing))),
        "same_currency": same_currency,
        "rate_check": (
            {
                "needed": exchanged_rate.needs_check,
                "last": _day(exchanged_rate.latest.effective_date),
            }
            if exchanged_rate is not None and not ended
            else None
        ),
        "needs_dates": schedule.state is TripScheduleState.UNSCHEDULED,
        "day": (
            {
                "sum": range_text(
                    MoneyRange(day.per_person, day.per_person),
                    there.code,
                    minor_units=there.minor_units,
                ),
                "for_whom": _("for each person") if day.travelers > 1 else "",
                "from": _amount(day.total, there.minor_units),
                "days": day.days,
                "travelers": day.travelers,
                "is_budget": is_budget,
            }
            if day is not None
            else None
        ),
        "enough": enough,
        "price_groups": build_price_groups(prices.current) if prices is not None else (),
        "newly_checked": (
            local_prices_text(len(prices.added)) if prices is not None and prices.added else ""
        ),
        "holidays": holidays,
        "payment": payment,
        "guide_url": (
            reverse("city_money_profile", args=(country.iso2, scenario.destination_city.slug))
            if scenario.destination_city is not None
            else reverse("country_money_profile", args=(country.iso2,))
        ),
        "offline_revision": offline_revision,
    }
