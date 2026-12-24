from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_http_methods

from apps.common.country_text import place_label
from apps.countries.models import City, Country, CountryCurrency
from apps.countries.scene_presentation import landmarks_of_the_day, place_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.models import CulturalProfile
from apps.culture.services import DestinationContext, build_destination_context
from apps.exchange.ai_quota import AIQuotaSurface, consume_ai_quota
from apps.exchange.ask import ANSWERED_HERE, REFUSED, About, Asked, read_question, with_choice
from apps.exchange.ask_ai import build_question_sorter, sort_question
from apps.exchange.ask_answers import (
    HOLIDAY_WINDOW_DAYS,
    Answer,
    Place,
    ask_url,
    build_answer,
    lacks_place,
    page_url,
    refusal_for,
    topic_links,
)
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import (
    PricedCity,
    city_for_country,
    place_prices,
    priced_cities,
)
from apps.exchange.forms import AskForm
from apps.exchange.price_check import ITEMS_BY_KEY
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


def _asked_from_address(request: HttpRequest, places: Mapping[str, Place]) -> Asked:
    query = request.GET
    about = query.get("about", "")
    place = _known_place(query.get("place", ""), places)
    item = query.get("item", "")
    return Asked(
        about=About(about) if about in set(About) else None,
        country=place.country_code if place else "",
        city=place.city_slug if place else "",
        item=item if item in ITEMS_BY_KEY else "",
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

    if asked.amount is None or city is None or asked.about is not About.USUAL:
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
    if city is not None and asked.about in {About.PRICE, About.CURRENCY}:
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

    def city(self, asked: Asked) -> PricedCity | None:
        return self.cities.get(asked.place) or self.cities.get(
            city_for_country(self.cities, asked.country)
        )

    def known(self, asked: Asked) -> Asked:
        """A place we do not have yet is no place: the person then chooses one we do."""

        if asked.country and _known_place(asked.place, self.places) is None:
            return replace(asked, country="", city="")
        return asked


def _answer_address(
    request: HttpRequest, asked: Asked, world: _World, *, gateway_factory: LatestGatewayFactory
) -> str:
    """Where a complete question is answered, or an empty string while something is missing."""

    if asked.about is None or lacks_place(asked):
        return ""
    if asked.about in REFUSED:
        return ask_url(asked.about, place=asked.place)
    home = world.cities.get(starting_home(request, world.cities))
    if home is None:
        return ""
    if asked.about in ANSWERED_HERE:
        item = asked.item if asked.about is About.PRICE else ""
        return ask_url(asked.about, place=asked.place, item=item)
    city = world.city(asked)
    return page_url(
        asked,
        city=city,
        place_currency=world.currency(asked)[0],
        home=home,
        local_amount=_local_amount(asked, city=city, gateway_factory=gateway_factory),
    )


def question_address(
    request: HttpRequest, question: str, *, gateway_factory: LatestGatewayFactory
) -> str:
    """For a field that mainly converts: where a real question goes, by fixed rules alone."""

    world = _World.read()
    asked = world.known(
        read_question(question, this_year=world.as_of.year, currency_of=world.codes)
    )
    if asked.about in {None, About.RATE}:
        return ""
    return _answer_address(request, asked, world, gateway_factory=gateway_factory) or ask_url(
        asked.about, item=asked.item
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
            context["not_understood"] = asked.about is None
        else:
            asked, status = Asked(), 422
    else:
        form = AskForm()
        asked = _asked_from_address(request, world.places)
    context["form"] = form
    asked = world.known(asked)

    url = _answer_address(request, asked, world, gateway_factory=latest_gateway_factory)
    if url and (request.method == "POST" or asked.about not in REFUSED | ANSWERED_HERE):
        return _see_other(url)

    place = _known_place(asked.place, world.places)
    facts = None
    if place is not None:
        facts = _place_facts(place, world.currency(asked)[0], as_of=world.as_of)
    if asked.about in REFUSED:
        context["refusal"] = refusal_for(asked.about, asked.country)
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
