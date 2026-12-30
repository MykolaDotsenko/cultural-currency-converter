"""Answers to a typed question, put together only from what is already reviewed."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from apps.common.country_text import in_place, local_name, of_place, with_article
from apps.common.data_text import local_text
from apps.common.device_time import last_day_with_a_rate
from apps.common.number_text import bare_amount, plain_amount
from apps.common.result_link import result_url
from apps.countries.travel_notice import holidays_note
from apps.culture.calendar import PublicHolidayContextItem
from apps.culture.currency_stories import spoken_name, story_url
from apps.culture.hourly_pay import SOURCE_NAME, SOURCE_URL, load_hourly_pay
from apps.culture.models import CashLevel
from apps.culture.price_list import price_amounts_text
from apps.culture.rate_history import called_old_since
from apps.culture.rate_teaser import money_country
from apps.culture.rates_through_time import VIEW_PLACES, RateQuestion
from apps.culture.rates_through_time_presentation import rates_url
from apps.culture.services import DestinationContext, TypicalPriceContext
from apps.culture.time_machine_presentation import thing_url
from apps.exchange.ask import NEEDS_PLACE, About, Asked
from apps.exchange.ask_dates import SUNDAY, DaysOff, past_day
from apps.exchange.ask_places import shown_name
from apps.exchange.ask_things import service_name
from apps.exchange.city_prices import PricedCity
from apps.exchange.enough_presentation import QUICK_STAYS
from apps.exchange.further import NOT_ALIKE, ORDERED_ITEMS
from apps.exchange.further_presentation import where_url
from apps.exchange.price_check import CHECK_ITEMS, ITEMS_BY_KEY, price_ends
from apps.exchange.price_check_presentation import price_check_url
from apps.exchange.usual_day import MoneyRange
from apps.exchange.usual_day_presentation import range_text
from apps.exchange.working_time_presentation import working_time_url

HOLIDAY_WINDOW_DAYS = 90
_LONGEST_LEAD = 90
_ABOUT_PAYING = re.compile(r"\b(?:cash|cards?|cashless|pay|paying|payments?|visa|euros?)\b", re.I)
_ABOUT_TIPS = re.compile(r"\b(?:tips?|tipping|service charge|gratuity)\b", re.I)
_ABOUT_CHANGING = re.compile(r"\b(?:change money|exchange)\b", re.I)
_ABOUT_EUROS = re.compile(r"\beuros?\b", re.I)
_CASH_LEADS: Mapping[str, str] = {
    CashLevel.OFTEN: gettext_lazy("Bring cash."),
    CashLevel.SOME: gettext_lazy("Carry a little cash."),
    CashLevel.RARE: gettext_lazy("A card is enough."),
}


@dataclass(frozen=True, slots=True)
class Link:
    label: str
    url: str


@dataclass(frozen=True, slots=True)
class Source:
    name: str
    url: str
    read: str


@dataclass(frozen=True, slots=True)
class Answer:
    question: str
    # Large, and short enough to be read at a glance. Empty when nothing was checked.
    lead: str = ""
    note: str = ""
    # Said before anything else when the answer is about a wider or another place than was asked.
    caveat: str = ""
    lines: tuple[str, ...] = ()
    rows: tuple[tuple[str, str, str], ...] = ()
    sources: tuple[Source, ...] = ()
    links: tuple[Link, ...] = field(default=())

    @property
    def is_long(self) -> bool:
        return len(self.lead) > 24


@dataclass(frozen=True, slots=True)
class Place:
    """Where a question is about: a country, and a city when one was named."""

    country_code: str
    country_name: str
    city_slug: str = ""
    city_name: str = ""

    @property
    def token(self) -> str:
        return f"{self.country_code}:{self.city_slug}" if self.city_slug else self.country_code

    @property
    def name(self) -> str:
        return self.city_name or with_article(self.country_name)

    @property
    def guide_url(self) -> str:
        if self.city_slug:
            return reverse("city_money_profile", args=(self.country_code, self.city_slug))
        return reverse("country_money_profile", args=(self.country_code,))


def lacks_place(asked: Asked) -> bool:
    if asked.about is About.STORY and asked.currency:
        return False
    return asked.about in NEEDS_PLACE and not asked.country


def question_text(about: About, name: str, *, item: str = "") -> str:
    place = in_place(name)
    thing = ITEMS_BY_KEY[item].one if item in ITEMS_BY_KEY else _("a meal")
    return {
        About.CASH: _("Do I need cash %(place)s?") % {"place": place},
        About.TIPPING: _("How much do I tip %(place)s?") % {"place": place},
        About.MACHINES: _("Where do I get cash %(place)s?") % {"place": place},
        About.PRICE: _("What does %(thing)s cost %(place)s?") % {"thing": thing, "place": place},
        About.HOLIDAYS: _("When is the next public holiday %(place)s?") % {"place": place},
        About.CURRENCY: _("Which money do I need %(place)s?") % {"place": place},
        About.PAY: _("What do people earn %(place)s?") % {"place": place},
        About.DAY: _("What does a day %(place)s cost?") % {"place": place},
        About.ENOUGH: _("Is my money enough %(place)s?") % {"place": place},
        About.USUAL: _("Is this a usual price %(place)s?") % {"place": place},
        About.STORY: _("Where does the money of %(place)s come from?") % {"place": of_place(name)},
        About.PAST: _("What was money worth %(place)s before?") % {"place": place},
    }[about]


def ask_url(
    about: About | None,
    *,
    place: str = "",
    item: str = "",
    amount: Decimal | None = None,
    **known: str | int,
) -> str:
    """An address that holds only values from our own lists, and numbers."""

    query = {"about": about.value if about else "", "place": place, "item": item, **known}
    if amount is not None:
        query["amount"] = bare_amount(amount)
    return f"{reverse('ask')}?{urlencode({key: value for key, value in query.items() if value})}"


def topic_links(
    place: Place, context: DestinationContext, *, without: About | None = None
) -> tuple[Link, ...]:
    """Questions with an answer ready for this place. One we cannot answer is not offered."""

    ready = {
        About.CASH: context.payment is not None,
        About.TIPPING: bool(_tipping(context)),
        About.PRICE: bool(context.prices),
        About.DAY: bool(context.prices),
        About.HOLIDAYS: context.calendar is not None or bool(holidays_note(context.country_code)),
        About.CURRENCY: True,
        About.MACHINES: bool(_machines(context)),
        About.PAY: load_hourly_pay().newest(place.country_code) is not None,
    }

    return tuple(
        Link(question_text(about, place.name), ask_url(about, place=place.token))
        for about, is_ready in ready.items()
        if is_ready and about is not without
    )


# --- Answers that another page already gives ------------------------------------------------------


def _amount(value: Decimal) -> str:
    return bare_amount(value)


def _year_url(asked: Asked, *, source: str, into: str, places: tuple[str, str]) -> str:
    """The average rate of a whole year between the countries of two currencies."""

    if asked.amount is None and not asked.currency:
        source, into = into, source
    home = money_country(source, prefer=places)
    there = money_country(into, prefer=places)
    if not home or not there or home == there:
        return ""
    amount = asked.amount or Decimal(100)
    # Wages of "120 złoty in 1965" were paid in the old ones, and the page finds those by itself.
    money = "" if called_old_since(home, source, asked.year) else source
    question = RateQuestion(VIEW_PLACES, home, there, asked.year, 0, amount, money=money)
    return rates_url(question)


def _rate_url(asked: Asked, *, place_currency: str, home_currency: str, home_country: str) -> str:
    source = asked.currency
    into = asked.into or (place_currency if place_currency != source else "")
    if not source and asked.into and place_currency not in {"", into}:
        # "The dollar in Ukraine" is about the money of Ukraine, wherever the reader lives.
        source = place_currency
    if not source:
        source = home_currency if into != home_currency else place_currency
    if not into or into == source:
        into = home_currency if home_currency != source else ("USD" if source != "USD" else "EUR")
    if not source:
        source = "USD" if into != "USD" else "EUR"
    day = past_day(asked.on, year=asked.year, today=last_day_with_a_rate())
    if asked.year and re.fullmatch(r"\d\d", asked.on):
        # A month is read off the chart of its days.
        month = {
            "amount": _amount(asked.amount or Decimal(1)),
            "source_currency": source if asked.amount is not None or asked.currency else into,
            "destination_currency": into if asked.amount is not None or asked.currency else source,
            "year": asked.year,
            "month": int(asked.on),
        }
        return f"{reverse('historical_rates')}?{urlencode(month)}"
    if day is None and asked.year:
        # A year has no day of its own, but it has an average.
        url = _year_url(asked, source=source, into=into, places=(asked.country, home_country))
        if url:
            return url
    if asked.amount is None and asked.into and not asked.currency:
        # "The dollar rate" asks what a dollar is worth, not what it takes to buy one.
        source, into = into, source
    if asked.amount is None and day is None:
        return reverse("currency_pair", args=(source.lower(), into.lower()))
    query = {
        "convert": "1",
        "amount": _amount(asked.amount or Decimal(100)),
        "source_currency": source,
        "destination_currency": into,
    }
    if day is not None:
        query |= {"rate_mode": "historical", "requested_date": day.isoformat()}
    return result_url(query)


def _buys_url(asked: Asked, *, city: PricedCity) -> str:
    """The sum in the money of the place, with what things cost there under it."""

    return result_url(
        {
            "convert": "1",
            "amount": _amount(asked.amount or Decimal(100)),
            "source_currency": asked.currency or city.currency.code,
            "destination_currency": city.currency.code,
            "destination_country": city.city.country.iso2,
            "destination_city_slug": city.city.slug,
        }
    )


def page_url(
    asked: Asked,
    *,
    city: PricedCity | None,
    place_currency: str,
    home: PricedCity,
    local_amount: Decimal | None,
    other: PricedCity | None = None,
) -> str:
    """The page that holds the whole answer, or an empty string when none does."""

    there = city.token if city else ""
    match asked.about:
        case About.RATE:
            return _rate_url(
                asked,
                place_currency=place_currency,
                home_currency=home.currency.code,
                home_country=home.city.country.iso2,
            )
        case About.BUYS if city is not None:
            return _buys_url(asked, city=city)
        case About.STORY:
            return story_url(asked.currency or place_currency)
        case About.FURTHER | About.DEARER:
            known = {one.key for one in ORDERED_ITEMS} | NOT_ALIKE
            item = asked.item if asked.item in known else "burger"
            return where_url(home=home.token, item=item, dearer=asked.about is About.DEARER)
        case About.GUIDE:
            return Place(asked.country, "", asked.city).guide_url
        case About.PAST:
            year = asked.year or 1985
            if asked.amount is None and (thing := asked.item or asked.thing):
                return thing_url(asked.country, year, thing=thing, city=asked.city)
            query = {"country": asked.country, "year": year}
            query["amount"] = _amount(asked.amount or Decimal(100))
            return f"{reverse('time_machine')}?{urlencode(query)}"
        case About.WORK if there:
            return working_time_url(home=there, item=asked.item or "burger")
        case About.COMPARE if there and other is not None and other.token != there:
            query = {"home": there, "there": other.token}
            return f"{reverse('usual_day')}?{urlencode(query)}"
        case About.USUAL if there:
            if local_amount is None:
                return f"{reverse('price_check')}?{urlencode({'there': there})}"
            return price_check_url(amount=local_amount, there=there, item=asked.item)
        case About.ENOUGH | About.DAY if there:
            if asked.about is About.DAY and not asked.days:
                return f"{reverse('usual_day')}?{urlencode({'there': there})}"
            query = {"there": there, "days": asked.days or QUICK_STAYS[1]}
            if asked.people:
                query["people"] = asked.people
            if asked.amount is not None:
                query["amount"] = _amount(asked.amount)
                query["currency"] = asked.currency
            return f"{reverse('is_it_enough')}?{urlencode(query)}"
    return ""


# --- Answers given here --------------------------------------------------------------------------


def _split(texts: Iterable[str]) -> tuple[str, tuple[str, ...]]:
    """Lift the first sentence out as the lead when it is short enough to be one."""

    lines = [local_text(text) for text in texts if text]
    if not lines:
        return "", ()
    first, stop, rest = lines[0].partition(". ")
    if len(first) > _LONGEST_LEAD:
        return "", tuple(lines)
    return f"{first}." if stop else first, tuple(line for line in (rest, *lines[1:]) if line)


def _payment_sources(context: DestinationContext) -> tuple[Source, ...]:
    payment = context.payment
    if payment is None:
        return ()
    return (
        Source(
            payment.source_name,
            payment.source_url,
            date_format(payment.verified_at, "SHORT_DATE_FORMAT"),
        ),
    )


def _cash(context: DestinationContext, level: str) -> dict[str, object]:
    payment = context.payment
    if payment is None:
        return {}
    said = [
        text
        for text in (payment.summary, payment.cash_usage, payment.payment_customs)
        if _ABOUT_PAYING.search(text)
    ]
    lead = _CASH_LEADS.get(level, "")
    lead, lines = (lead, tuple(map(local_text, said))) if lead else _split(said)
    if not lead and not lines:
        return {}
    return {"lead": lead, "lines": lines, "sources": _payment_sources(context)}


# What the Commission says about cards and cash machines that offer to charge in another currency.
_TERMINAL_SOURCE = Source(
    gettext_lazy("European Commission: questions about paying across borders"),
    "https://finance.ec.europa.eu/system/files/2019-12/"
    "120314-cross-border-payments-directive-faq_en.pdf",
    "",
)


def terminal_answer() -> Answer:
    """The same in every country, so it needs no place."""

    return Answer(
        question=_("Local money or my own on the card terminal?"),
        lead=_("You can choose the local money."),
        note=_("Then your own bank converts the sum, at its own rate."),
        lines=(
            _(
                "If you choose your own currency, the shop or the cash machine converts the sum on "
                "the spot, for a fee. You see the final sum at once."
            ),
            _(
                "In the European Union the screen has to show both sums and the mark-up over the "
                "rate of the European Central Bank. Compare it with what your own bank takes."
            ),
        ),
        sources=(_TERMINAL_SOURCE,),
    )


_SMALLEST_STEP = Decimal(10)


def _rounded(value: Decimal) -> str:
    """Three figures are all that an average can carry: 9120, 109 000, 432 000."""

    step = max(Decimal(1).scaleb(value.adjusted() - 2), _SMALLEST_STEP)
    return plain_amount((value / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step)


def _pay(
    country_code: str,
    *,
    asked: Asked,
    local_amount: Decimal | None,
    city: PricedCity | None,
    home: PricedCity,
    units_per_home: Mapping[str, Decimal],
) -> dict[str, object]:
    pay = load_hourly_pay().newest(country_code)
    if pay is None:
        return {}
    code, a_month = pay.currency_code, pay.a_year / 12
    rate = units_per_home.get(code)
    lines = []
    if rate and code != home.currency.code:
        lines.append(
            _("That is about %(amount)s %(code)s a month.")
            % {"amount": _rounded(a_month / rate), "code": home.currency.code}
        )
    if asked.amount is not None and local_amount and asked.currency != code:
        lines.append(
            _("%(amount)s is about %(local)s.")
            % {
                "amount": f"{plain_amount(asked.amount)} {asked.currency}",
                "local": f"{plain_amount(local_amount)} {code}",
            }
        )
    lines.append(
        _("%(amount)s %(code)s a year. High pay pulls an average up, so many people earn less.")
        % {"amount": _rounded(pay.a_year), "code": code}
    )
    links = []
    if city is not None:
        links.append(
            Link(_("Prices in working time"), working_time_url(home=city.token, item="burger"))
        )
    return {
        "lead": _("About %(amount)s %(code)s a month")
        % {"amount": _rounded(a_month), "code": code},
        "note": _("Average full-time pay across all jobs, before tax, %(year)s.")
        % {"year": pay.year},
        "lines": tuple(lines),
        "sources": (Source(SOURCE_NAME, SOURCE_URL, ""),),
        "links": tuple(links),
    }


def _tipping(context: DestinationContext) -> dict[str, object]:
    payment = context.payment
    if payment is None:
        return {}
    texts = [payment.tipping]
    if not payment.tipping and _ABOUT_TIPS.search(payment.summary):
        texts = [payment.summary]
    lead, lines = _split(texts)
    if not lead and not lines:
        return {}
    return {
        "lead": lead,
        "lines": lines,
        "sources": _payment_sources(context),
        "links": (
            Link(
                _("Work out a bill with the tip"),
                f"{reverse('bill')}?{urlencode({'country': context.country_code})}",
            ),
        ),
    }


def _machines(context: DestinationContext) -> dict[str, object]:
    payment = context.payment
    if payment is None:
        return {}
    texts = [payment.atm_notes]
    if _ABOUT_CHANGING.search(payment.cash_usage):
        texts.append(payment.cash_usage)
    lead, lines = _split(texts)
    if not lead and not lines:
        return {}
    return {"lead": lead, "lines": lines, "sources": _payment_sources(context)}


def _price(
    price: TypicalPriceContext | None,
    item: str,
    *,
    city: PricedCity | None,
    home: PricedCity,
    units_per_home: Mapping[str, Decimal],
) -> dict[str, object]:
    if price is None or city is None:
        return {}
    rate = units_per_home.get(price.currency_code)
    own = ""
    if rate and price.currency_code != home.currency.code:
        low, high = price_ends(price)
        own = range_text(
            MoneyRange(low / rate, high / rate),
            home.currency.code,
            minor_units=home.currency.minor_units,
        )
    # A museum and a ride are another one in every city, so the page says which.
    lines = [ITEMS_BY_KEY[item].hint or f"{local_text(price.label)}.", local_text(price.detail)]
    if not price.city_slug:
        lines.append(
            _("This price is for all of %(country_in_sentence)s, not for one city.")
            % {"country_in_sentence": of_place(price.country_name)}
        )
    check = urlencode({"there": city.token, "item": item})
    links = [Link(_("Check a price you see"), f"{reverse('price_check')}?{check}")]
    if item in {one.key for one in ORDERED_ITEMS}:
        links.append(
            Link(
                _("Where %(one)s costs more") % {"one": ITEMS_BY_KEY[item].one},
                where_url(home=city.token, item=item, dearer=True),
            )
        )
    return {
        "lead": f"{price_amounts_text(price)} {price.currency_code}",
        "note": _("About %(own)s.") % {"own": own} if own else "",
        "lines": tuple(line for line in lines if line),
        "sources": (
            Source(
                price.source_name,
                price.source_url,
                date_format(price.observed_at, "SHORT_DATE_FORMAT"),
            ),
        ),
        "links": tuple(links),
    }


def _day_text(holiday: PublicHolidayContextItem) -> str:
    first = date_format(holiday.date, "l, j E")
    if holiday.end_date is None:
        return first
    return f"{date_format(holiday.date, 'j E')} \u2013 {date_format(holiday.last_day, 'j E')}"


def _named_days(asked_for: DaysOff, place: str) -> dict[str, object]:
    """The days off on the very day, or in the very month, that the question names."""

    days = asked_for.days
    if asked_for.whole_month:
        question = _("Public holidays %(place)s: %(month)s") % {
            "place": in_place(place),
            "month": date_format(asked_for.first, "F Y"),
        }
        lead = (
            ngettext("%(count)s public holiday", "%(count)s public holidays", len(days))
            % {"count": len(days)}
            if days
            else _("No public holidays")
        )
        note = ""
        rows = tuple((_day_text(day), capfirst(local_text(day.name)), day.note) for day in days)
    else:
        question = _("Is %(day)s a public holiday %(place)s?") % {
            "day": date_format(asked_for.first, "j E"),
            "place": in_place(place),
        }
        lead = _("Yes") if days else _("No")
        note = date_format(asked_for.first, "l, j E Y")
        if days:
            note = f"{note}: {local_text(days[0].name)}."
        rows = ()
    closed = _("Banks and many shops may be closed. We do not know the hours of a single shop.")
    return {
        "question": question,
        "lead": lead,
        "note": note,
        "lines": (
            *((days[0].note,) if days and not rows and days[0].note else ()),
            closed if days else _("We do not know the opening hours of shops and museums."),
        ),
        "rows": rows,
        "sources": tuple(
            Source(name, url, "")
            for name, url in dict.fromkeys((day.source_name, day.source_url) for day in days)
        ),
    }


def _holidays(context: DestinationContext) -> dict[str, object]:
    if note := holidays_note(context.country_code):
        return {"lead": _("No day off right now"), "note": note}
    calendar = context.calendar
    if calendar is None:
        return {}
    days = (*calendar.today, *calendar.upcoming)
    first, rest = days[0], days[1:]
    when = _("Today") if calendar.today else _day_text(first)
    return {
        "lead": when,
        "note": f"{capfirst(local_text(first.name))}.",
        "lines": (
            *((first.note,) if first.note else ()),
            _("Banks and many shops may be closed. We do not know the hours of a single shop."),
        ),
        "rows": tuple((_day_text(day), capfirst(local_text(day.name)), day.note) for day in rest),
        "sources": tuple(
            Source(name, url, "")
            for name, url in dict.fromkeys((day.source_name, day.source_url) for day in days)
        ),
    }


def _currency(
    context: DestinationContext,
    code: str,
    fallback_name: str,
    *,
    home: PricedCity,
    units_per_home: Mapping[str, Decimal],
    asked: Asked,
) -> dict[str, object]:
    if not code:
        return {}
    name = spoken_name(code, fallback_name)
    lines = []
    if context.payment:
        said = (context.payment.summary, context.payment.cash_usage)
        lines = [local_text(text) for text in said if code != "EUR" and _ABOUT_EUROS.search(text)]
    caveat = ""
    if asked.currency not in {"", code} and not (asked.currency == "EUR" and lines):
        caveat = _(
            "Prices there are in %(code)s. We have found no source that says shops take %(other)s, "
            "so do not count on it."
        ) % {"code": code, "other": asked.currency}
    links = [Link(_("The story of the %(name)s") % {"name": of_place(name)}, story_url(code))]
    rate = units_per_home.get(code)
    note = ""
    if rate and code != home.currency.code:
        # One euro is a fine amount of yen, one yen is not a sum anyone holds.
        amount = Decimal(1) if rate >= 1 else Decimal(100)
        worth = (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        note = _("%(amount)s %(code)s is about %(plain_amount)s %(code_2)s.") % {
            "amount": _amount(amount),
            "code": home.currency.code,
            "plain_amount": plain_amount(worth),
            "code_2": code,
        }
        links.insert(
            0,
            Link(
                _("%(code)s to %(code_2)s") % {"code": home.currency.code, "code_2": code},
                reverse("currency_pair", args=(home.currency.code.lower(), code.lower())),
            ),
        )
    return {
        "lead": _("The %(name)s, %(code)s") % {"name": local_name(name), "code": code},
        "note": note,
        "caveat": caveat,
        "lines": tuple(lines),
        "sources": _payment_sources(context) if lines else (),
        "links": tuple(links),
    }


def build_answer(
    asked: Asked,
    *,
    place: Place,
    context: DestinationContext,
    cash_level: str,
    currency: tuple[str, str],
    price: TypicalPriceContext | None,
    city: PricedCity | None,
    home: PricedCity,
    units_per_home: Mapping[str, Decimal],
    local_amount: Decimal | None = None,
    days_off: DaysOff | None = None,
) -> Answer:
    item = asked.item or "meal"
    name = place.name
    match asked.about:
        case About.CASH:
            parts = _cash(context, cash_level)
            if parts and (service := service_name(asked.thing)):
                parts["lines"] = (
                    *parts["lines"],
                    _("We have not checked %(name)s itself. Ask your bank before you go.")
                    % {"name": service},
                )
        case About.TIPPING:
            parts = _tipping(context)
        case About.MACHINES:
            parts = _machines(context)
        case About.PRICE:
            parts = _price(price, item, city=city, home=home, units_per_home=units_per_home)
            if parts and city is not None and price is not None and price.city_slug:
                # Prices belong to a city, also when only its country was named.
                name = city.city.name
        case About.HOLIDAYS:
            parts = _named_days(days_off, name) if days_off else _holidays(context)
            if parts and asked.on == SUNDAY:
                parts["caveat"] = _(
                    "We do not know which shops open on Sundays. This is the next public holiday."
                )
        case About.CURRENCY:
            parts = _currency(
                context, *currency, home=home, units_per_home=units_per_home, asked=asked
            )
        case About.PAY:
            parts = _pay(
                place.country_code,
                asked=asked,
                local_amount=local_amount,
                city=city,
                home=home,
                units_per_home=units_per_home,
            )
            # Pay is known for a whole country, also when a city was named.
            name = with_article(place.country_name)
        case _:
            raise ValueError("This question is answered on another page.")
    unknown = local_name(shown_name(asked.named))
    if parts and unknown:
        parts["caveat"] = _("%(name)s has no guide here yet, so this is about %(place)s.") % {
            "name": unknown,
            "place": of_place(name),
        }
    parts.setdefault("question", question_text(asked.about, name, item=item))
    return Answer(**parts)


def cities_answer(
    country_name: str, prices: Mapping[PricedCity, Mapping[str, TypicalPriceContext]]
) -> Answer:
    """The cities of one country beside each other. They are not ranked: see the note."""

    rows = []
    for city, own in prices.items():
        said = [
            f"{item.name}: {price_amounts_text(price)} {price.currency_code}"
            for item in CHECK_ITEMS
            if (price := own.get(item.category)) is not None and price.city_slug
        ]
        rows.append((local_name(city.city.name), ", ".join(said) or _("no price of its own"), ""))
    alone = len(rows) < 2
    first, second = [*prices, None, None][:2]
    links = []
    if first is not None and second is not None:
        links.append(
            Link(
                _("Compare a day in two cities"),
                f"{reverse('usual_day')}?{urlencode({'home': first.token, 'there': second.token})}",
            )
        )
    return Answer(
        question=_("Which city %(place)s costs less?") % {"place": in_place(country_name)},
        lead=_("We cannot name one yet."),
        note=_("We have checked only one city there.")
        if alone
        else _("We have checked different things in each city, so a ranking would be a guess."),
        rows=tuple(rows),
        links=tuple(links),
    )


# --- Questions nobody should ask us --------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Refusal:
    title: str
    detail: str
    link: Link | None = None


REFUSALS: Mapping[About, Refusal] = {
    About.SAFETY: Refusal(
        gettext_lazy("We do not answer questions about safety."),
        gettext_lazy(
            "Read the travel advice of your own government. It is kept up to date for each country."
        ),
    ),
    About.LAW: Refusal(
        gettext_lazy("We do not answer questions about law, visas or tax."),
        gettext_lazy(
            "Ask the embassy or the customs office of the country. Their word is the one that counts."
        ),
    ),
    About.HEALTH: Refusal(
        gettext_lazy("We do not answer questions about health."),
        gettext_lazy("Ask a doctor or a travel clinic before you go."),
        Link(
            gettext_lazy("World Health Organization: travel and health"),
            "https://www.who.int/health-topics/travel-and-health",
        ),
    ),
    About.INVESTMENT: Refusal(
        gettext_lazy("We do not say where a rate will go or when to exchange."),
        gettext_lazy("Nobody can know that. We only show the rate of today and of past days."),
    ),
}
_EU_CASH_RULES = Link(
    gettext_lazy("European Commission: carrying cash across the EU border"),
    "https://taxation-customs.ec.europa.eu/customs/prohibitions-restrictions/eu-cash-controls_en",
)
_IN_THE_EU = frozenset({"CZ", "DE", "DK", "ES", "FI", "FR", "IT", "NL", "PL", "PT", "SE"})


def refusal_for(about: About, country_code: str) -> Refusal:
    refusal = REFUSALS[about]
    if about is About.LAW and country_code in _IN_THE_EU:
        return replace(refusal, link=_EU_CASH_RULES)
    return refusal
