from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_http_methods

from apps.common.country_text import place_label
from apps.common.number_text import plain_amount
from apps.countries.currency_list import currency_of_place
from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.countries.scene_presentation import landmarks_of_the_day, place_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.models import CulturalProfile
from apps.culture.services import DestinationContext, build_destination_context
from apps.exchange.ai_quota import AIQuotaSurface, consume_ai_quota
from apps.exchange.ask import (
    ANSWERED_HERE,
    MAX_DAYS,
    MAX_PEOPLE,
    MOST_MONEY,
    REFUSED,
    About,
    Asked,
    names_a_loose_sum,
    read_question,
    with_choice,
)
from apps.exchange.ask_ai import build_question_sorter, sort_question
from apps.exchange.ask_answers import (
    HOLIDAY_WINDOW_DAYS,
    Answer,
    Link,
    Place,
    ask_url,
    build_answer,
    cities_answer,
    lacks_place,
    page_url,
    refusal_for,
    terminal_answer,
    topic_links,
)
from apps.exchange.ask_dates import find_days_off, known_date
from apps.exchange.ask_gaps import Gap, build_gap, gap_url, has_gap
from apps.exchange.ask_places import shown_name
from apps.exchange.ask_things import SERVICES, SOMETHING_ELSE, THINGS
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import (
    PricedCity,
    city_for_country,
    place_prices,
    priced_cities,
    prices_by_city,
)
from apps.exchange.forms import AskForm
from apps.exchange.price_check import ITEMS_BY_KEY
from apps.exchange.web.by_currency import money_alone_url
from apps.exchange.web.city_rates import rates_from_home
from apps.exchange.web.usual_day import starting_home

logger = logging.getLogger("cultural_currency.exchange")

LatestGatewayFactory = Callable[[], LatestQuoteGateway]

# One of each kind, so a reader sees at once what can be asked.
EXAMPLES = (
    (gettext_lazy("Do I need cash in Berlin?"), About.CASH, "DE:berlin", ""),
    (gettext_lazy("How much do I tip in New York?"), About.TIPPING, "US:new-york", ""),
    (gettext_lazy("What does a coffee cost in Tokyo?"), About.PRICE, "JP:tokyo", "coffee"),
    (gettext_lazy("When is the next public holiday in Spain?"), About.HOLIDAYS, "ES", ""),
)


@dataclass(frozen=True, slots=True)
class Example:
    question: str
    url: str
    scene: dict[str, str] | None


def _places() -> dict[str, Place]:
    """Every country and city that can be asked about, by the token used in an address."""

    found = {
        country.iso2: Place(country.iso2, country.name)
        for country in Country.objects.filter(is_active=True).order_by("name")
    }
    for city in (
        City.objects.filter(is_active=True, country__is_active=True)
        .select_related("country")
        .order_by("name")
    ):
        place = Place(city.country.iso2, city.country.name, city.slug, city.name)
        found[place.token] = place
    return found


def _currencies() -> dict[str, tuple[str, str]]:
    links = CountryCurrency.objects.current().primary().select_related("currency", "country")
    return {link.country.iso2: (link.currency.code, link.currency.name) for link in links}


def _known_place(token: str, places: Mapping[str, Place]) -> Place | None:
    text = token.strip()
    return places.get(text) or places.get(text.partition(":")[0].upper())


def _codes() -> set[str]:
    return set(Currency.objects.values_list("code", flat=True))


def _number_from_address(text: str) -> Decimal | None:
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and 0 < value < MOST_MONEY else None


def _count_from_address(text: str, most: int) -> int:
    return int(text) if text.isascii() and text.isdigit() and 0 < int(text[:6]) <= most else 0


def _asked_from_address(request: HttpRequest, places: Mapping[str, Place]) -> Asked:
    query = request.GET
    about = query.get("about", "")
    place = _known_place(query.get("place", ""), places)
    item, named, thing = (query.get(name, "") for name in ("item", "named", "thing"))
    other = _known_place(query.get("other", ""), places)
    currency = query.get("currency", "").upper()
    amount = _number_from_address(query.get("amount", "")) if currency in _codes() else None
    return Asked(
        about=About(about) if about in set(About) else None,
        country=place.country_code if place else "",
        city=place.city_slug if place else "",
        item=item if item in ITEMS_BY_KEY else "",
        on=known_date(query.get("on", "")),
        named=named if shown_name(named) else "",
        thing=thing if thing in THINGS or thing in SERVICES or thing == SOMETHING_ELSE else "",
        other=other.token if other else "",
        amount=amount,
        currency=currency
        if amount is not None or (about == About.CURRENCY and currency in _codes())
        else "",
        days=_count_from_address(query.get("days", ""), MAX_DAYS),
        people=_count_from_address(query.get("people", ""), MAX_PEOPLE),
        year=_count_from_address(query.get("year", ""), timezone.localdate().year),
    )


def _place_facts(place: Place, currency_code: str, *, as_of: date) -> DestinationContext:
    return build_destination_context(
        country_code=place.country_code,
        converted_amount=Decimal(0),
        quote_currency=currency_code,
        as_of=as_of,
        city_slug=place.city_slug,
        holiday_days=HOLIDAY_WINDOW_DAYS,
    ) or DestinationContext(place.country_code, place.country_name, as_of, None, ())


def _local_amount(
    asked: Asked,
    *,
    city: PricedCity | None,
    gateway_factory: LatestGatewayFactory,
) -> Decimal | None:
    """A price named in other money, in the money of the place, as a price tag would show it."""

    if asked.amount is None or city is None:
        return None
    if asked.about not in {About.USUAL, About.PRICE, About.PAY}:
        return None
    code = city.currency.code
    if asked.currency == code:
        return asked.amount
    source = next(
        (
            link.currency
            for link in CountryCurrency.objects.current()
            .filter(currency__code=asked.currency)
            .select_related("currency")
        ),
        None,
    )
    if source is None:
        return None
    rate = rates_from_home(source, [city.currency], gateway=gateway_factory()).units_per_home.get(
        code
    )
    if rate is None:
        return None
    unit = Decimal(1).scaleb(-city.currency.minor_units)
    return (asked.amount * rate).quantize(unit, rounding=ROUND_HALF_UP) or None


def _answer(
    request: HttpRequest,
    asked: Asked,
    *,
    place: Place,
    context: DestinationContext,
    world: _World,
    gateway_factory: LatestGatewayFactory,
) -> Answer:
    home = world.cities[starting_home(request, world.cities)]
    city = world.city(asked)
    price = None
    if asked.about is About.PRICE and city is not None:
        prices = place_prices(city, as_of=world.as_of)
        if not asked.item and ITEMS_BY_KEY["meal"].category not in prices:
            asked = replace(asked, item="burger")
        price = prices.get(ITEMS_BY_KEY[asked.item or "meal"].category)
    rates: Mapping[str, Decimal] = {}
    if city is not None and asked.about in {About.PRICE, About.CURRENCY, About.PAY}:
        rates = rates_from_home(
            home.currency, [city.currency], gateway=gateway_factory()
        ).units_per_home
    level = (
        CulturalProfile.objects.filter(country__iso2=place.country_code)
        .values_list("cash_level", flat=True)
        .first()
        if context.payment
        else ""
    )
    return build_answer(
        asked,
        place=place,
        context=context,
        cash_level=level or "",
        currency=world.currency(asked),
        price=price,
        city=city,
        home=home,
        units_per_home=rates,
        local_amount=_local_amount(asked, city=city, gateway_factory=gateway_factory)
        if asked.about is About.PAY
        else None,
        days_off=find_days_off(
            asked.on,
            country_code=place.country_code,
            city_slug=place.city_slug,
            today=world.as_of,
        )
        if asked.about is About.HOLIDAYS
        else None,
    )


def _gap(
    request: HttpRequest, asked: Asked, world: _World, *, gateway_factory: LatestGatewayFactory
) -> Gap:
    """Name what we do not have, with the nearest thing that we do have beside it."""

    city = world.city(asked)
    near = replace(asked, named="", thing="")
    onward = (
        ""
        if has_gap(near) or not near.country
        else _answer_address(request, near, world, gateway_factory=gateway_factory)
    )
    local = _local_amount(asked, city=city, gateway_factory=gateway_factory)
    worth = ""
    if local is not None and city is not None and asked.currency != city.currency.code:
        worth = _("%(amount)s is about %(local)s.") % {
            "amount": f"{plain_amount(asked.amount or local)} {asked.currency}",
            "local": f"{plain_amount(local)} {city.currency.code}",
        }
    return build_gap(
        asked,
        country_name=place.country_name if (place := world.places.get(asked.country)) else "",
        city=city,
        other=world.at(asked.other),
        prices=place_prices(city, as_of=world.as_of) if city else {},
        onward=onward,
        worth=worth,
        rate=_rate_link(asked, home=starting_home(request, world.cities), world=world),
    )


def _rate_link(asked: Asked, *, home: str, world: _World) -> Link | None:
    """Without a guide to a country, the rate of its money is still something we know."""

    money = currency_of_place().get(shown_name(asked.named))
    city = world.at(home)
    source = asked.currency or (city.currency.code if city else "")
    if not money or not source or source == money:
        return None
    return Link(
        _("See the rate: %(base)s to %(quote)s") % {"base": source, "quote": money},
        money_alone_url(source, money, asked.amount if asked.currency else None),
    )


def _understand(
    request: HttpRequest, question: str, places: dict[str, Place], currencies: Mapping[str, str]
) -> tuple[Asked, str]:
    """Read by rules first; a model is asked only about what they left open."""

    start = _known_place(request.POST.get("place", ""), places)
    here = (start.country_code, start.city_slug) if start else ("", "")
    year = timezone.localdate().year
    asked = read_question(question, this_year=year, currency_of=currencies, place=here)
    if asked.about is not None:
        return asked, "rules"
    sorter = build_question_sorter()
    if sorter is None or consume_ai_quota(request, AIQuotaSurface.EXPLANATION) is not None:
        return asked, "rules"
    labels = {
        token: place_label(place.city_name, place.country_name) for token, place in places.items()
    }
    choice = sort_question(sorter, question, places=labels)
    if choice is None:
        return asked, "unavailable"
    # A place named in the question beats the page it was asked on, whoever read it.
    chosen = with_choice(
        read_question(question, this_year=year, currency_of=currencies),
        about=choice.about,
        place=choice.place,
        item=choice.item,
    )
    if not chosen.country:
        chosen = replace(chosen, country=here[0], city=here[1])
    return chosen, "model"


@dataclass(frozen=True, slots=True)
class _World:
    """What every question needs, read once per request."""

    as_of: date
    places: dict[str, Place]
    currencies: dict[str, tuple[str, str]]
    cities: dict[str, PricedCity]

    @classmethod
    def read(cls) -> _World:
        as_of = timezone.localdate()
        return cls(as_of, _places(), _currencies(), priced_cities(as_of=as_of))

    @property
    def codes(self) -> dict[str, str]:
        return {country: code for country, (code, _name) in self.currencies.items()}

    def currency(self, asked: Asked) -> tuple[str, str]:
        return self.currencies.get(asked.country, ("", ""))

    def at(self, token: str) -> PricedCity | None:
        country = token.partition(":")[0]
        return self.cities.get(token) or self.cities.get(city_for_country(self.cities, country))

    def city(self, asked: Asked) -> PricedCity | None:
        return self.at(asked.place)

    def known(self, asked: Asked) -> Asked:
        """A place we do not have yet is no place: the person then chooses one we do."""

        if asked.country and _known_place(asked.place, self.places) is None:
            return replace(asked, country="", city="")
        return asked


def _answer_address(
    request: HttpRequest, asked: Asked, world: _World, *, gateway_factory: LatestGatewayFactory
) -> str:
    """Where a complete question is answered, or an empty string while something is missing."""

    if asked.about in REFUSED:
        return ask_url(asked.about, place=asked.place)
    if has_gap(asked):
        return gap_url(asked)
    if asked.about is None or lacks_place(asked):
        return ""
    home = world.cities.get(starting_home(request, world.cities))
    if home is None:
        return ""
    if asked.about in ANSWERED_HERE:
        with_sum = asked.about is About.PAY and asked.amount is not None
        return ask_url(
            asked.about,
            place=asked.place if asked.about is not About.TERMINAL else "",
            item=asked.item if asked.about is About.PRICE else "",
            named=asked.named if asked.about is not About.TERMINAL else "",
            thing=asked.thing,
            on=asked.on,
            amount=asked.amount if with_sum else None,
            currency=asked.currency
            if with_sum
            or (asked.about is About.CURRENCY and asked.currency != world.currency(asked)[0])
            else "",
        )
    city = world.city(asked)
    return page_url(
        asked,
        city=city,
        place_currency=world.currency(asked)[0],
        home=home,
        local_amount=_local_amount(asked, city=city, gateway_factory=gateway_factory),
        other=world.at(asked.other),
    )


def question_address(
    request: HttpRequest, question: str, *, gateway_factory: LatestGatewayFactory
) -> str:
    """For a field that mainly converts: where a real question goes, by fixed rules alone."""

    world = _World.read()
    asked = world.known(
        read_question(question, this_year=world.as_of.year, currency_of=world.codes)
    )
    # "100 euros in yen" is what the field is for. A day, a year or a rate without a sum is not.
    converts = asked.about is About.RATE and asked.amount is not None and not asked.on
    converts = converts and not asked.year
    # "How much is 100 in Spain" leaves the money unsaid, and the converter knows the person's own.
    loose = asked.about in {About.DAY, About.GUIDE} and not asked.days
    converts |= loose and names_a_loose_sum(question)
    if (converts or asked.about is None) and not has_gap(asked):
        return ""
    return _answer_address(request, asked, world, gateway_factory=gateway_factory) or ask_url(
        asked.about,
        item=asked.item,
        thing=asked.thing if asked.about is About.PAST else "",
        year=asked.year if asked.about is About.PAST else 0,
    )


def _examples(places: Mapping[str, Place]) -> tuple[Example, ...]:
    """The example questions about known places, each with a photograph of its place."""

    return tuple(
        Example(
            str(text),
            ask_url(about, place=token, item=item),
            place_scene_component(places[token].country_code, places[token].city_slug),
        )
        for text, about, token, item in EXAMPLES
        if token in places
    )


def _welcome_scene(examples: tuple[Example, ...]) -> dict[str, str] | None:
    """A photograph of the day that no example below already shows."""

    shown = {example.scene["src"] for example in examples if example.scene}
    day = landmarks_of_the_day(timezone.localdate(), len(EXAMPLES) + 1)
    return next((scene for scene in day if scene["src"] not in shown), None)


def _see_other(url: str) -> HttpResponse:
    response = HttpResponseRedirect(url)
    response.status_code = 303
    return response


@require_http_methods(["GET", "HEAD", "POST"])
def ask_view(request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory) -> HttpResponse:
    """Answer one typed question, or say plainly what can be asked.

    The question arrives by POST and is answered at an address that holds only what was understood,
    so its own words never reach a log, a history or a shared link.
    """

    world = _World.read()
    context: dict[str, object] = {"sorted_by_model": build_question_sorter() is not None}
    status = 200
    if request.method == "POST":
        form = AskForm(request.POST)
        if form.is_valid():
            asked, method = _understand(
                request, form.cleaned_data["question"], world.places, world.codes
            )
            logger.info(
                "question_read",
                extra={"about": asked.about.value if asked.about else "none", "method": method},
            )
            context["not_understood"] = asked.about is None and not has_gap(asked)
        else:
            asked, status = Asked(), 422
    else:
        form = AskForm()
        asked = _asked_from_address(request, world.places)
    context["form"] = form
    asked = world.known(asked)

    url = _answer_address(request, asked, world, gateway_factory=latest_gateway_factory)
    gap = asked.about not in REFUSED and has_gap(asked)
    if url and (request.method == "POST" or not (gap or asked.about in REFUSED | ANSWERED_HERE)):
        return _see_other(url)

    place = _known_place(asked.place, world.places)
    facts = None
    if place is not None:
        facts = _place_facts(place, world.currency(asked)[0], as_of=world.as_of)
    if asked.about in REFUSED:
        context["refusal"] = refusal_for(asked.about, asked.country)
    elif gap:
        context["gap"] = _gap(request, asked, world, gateway_factory=latest_gateway_factory)
    elif asked.about is About.TERMINAL:
        context["answer"] = terminal_answer()
    elif asked.about is About.CITIES and place is not None:
        near = [one for one in world.cities.values() if one.city.country.iso2 == asked.country]
        prices = prices_by_city(near, as_of=world.as_of)
        context["answer"] = cities_answer(
            place.country_name, {one: prices[one.token] for one in near}
        )
    elif url and place is not None and facts is not None:
        context["answer"] = _answer(
            request,
            asked,
            place=place,
            context=facts,
            world=world,
            gateway_factory=latest_gateway_factory,
        )
    elif asked.about is not None and lacks_place(asked):
        context["choose_place"] = {
            "about": asked.about.value,
            "item": asked.item,
            "thing": asked.thing if asked.about is About.PAST else "",
            "year": asked.year,
            "cities": [one for one in world.places.values() if one.city_slug],
            "countries": [one for one in world.places.values() if not one.city_slug],
        }
    elif asked.about is not None:
        context["unavailable"] = True

    if place is not None and facts is not None:
        context |= {
            "place": place,
            "theme": country_theme_key(place.country_code),
            "scene": place_scene_component(place.country_code, place.city_slug),
            "currency_code": world.currency(asked)[0],
            "topics": topic_links(place, facts, without=asked.about),
        }
    else:
        examples = () if "choose_place" in context else _examples(world.places)
        context |= {"examples": examples, "scene": _welcome_scene(examples)}
    return render(request, "pages/ask.html", context, status=status)
