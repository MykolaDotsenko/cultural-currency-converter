from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.common.country_text import local_name, local_order
from apps.countries.models import Country, CountryCurrency, Currency
from apps.culture.models import CulturalProfile
from apps.culture.tipping import tip_habit
from apps.exchange.bill import MAX_BILL_PEOPLE, split_bill
from apps.exchange.bill_presentation import (
    build_bill_component,
    build_custom_component,
    tip_choices,
    tip_key,
)
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.cash_forms import BillForm
from apps.exchange.web.city_rates import rates_from_home
from apps.exchange.web.common import is_htmx
from apps.exchange.web.remembered import recall
from apps.exchange.web.usual_day import stepped

LatestGatewayFactory = Callable[[], LatestQuoteGateway]


def _places() -> dict[str, CountryCurrency]:
    links = CountryCurrency.objects.current(timezone.localdate()).primary()
    return {
        link.country.iso2: link
        for link in links.select_related("country", "currency").order_by("valid_from")
    }


def _form(
    request: HttpRequest, places: dict[str, CountryCurrency], currencies: dict[str, Currency]
) -> BillForm:
    """Whatever was not named gets a starting answer. A new country brings its own custom."""

    query = request.GET
    known = recall(request)
    home = query.get("home", "").strip().upper() or known.money_among(currencies) or "EUR"
    country = query.get("country", "").strip().upper()
    if not country:
        country = known.place_country
    if country not in places and not query.get("country"):
        country = "US" if home != "USD" and "US" in places else next(iter(places))
    people = query.get("people", "2")
    if direction := {"people:more": 1, "people:less": -1}.get(query.get("step", "")):
        people = stepped(people, direction, low=1, high=MAX_BILL_PEOPLE)
    tip = query.get("tip", "")
    # The tip belongs to the country it was chosen for.
    if not tip or query.get("tip_for", country) != country:
        tip = tip_key(tip_habit(country).start)
    data = {
        "country": country,
        "home": home,
        "amount": query.get("amount", ""),
        "people": people,
        "tip": tip,
    }
    return BillForm(
        data,
        currencies=currencies,
        there={code: link.currency for code, link in places.items()},
        countries=sorted(
            ((code, local_name(link.country.name)) for code, link in places.items()),
            key=lambda choice: local_order(places[choice[0]].country.name),
        ),
    )


def _component(
    form: BillForm,
    places: dict[str, CountryCurrency],
    currencies: dict[str, Currency],
    *,
    gateway_factory: LatestGatewayFactory,
) -> dict[str, object]:
    data = form.cleaned_data
    link = places[data["country"]]
    home = currencies[data["home"]]
    there = link.currency
    rates = rates_from_home(home, (there,), gateway=gateway_factory())
    bill = split_bill(
        data["sum"], tip=data["tip"], people=data["people"], minor_units=there.minor_units
    )
    return build_bill_component(
        bill,
        country=link.country,
        there=there,
        home=home,
        quote=rates.quotes[0] if rates.quotes else None,
        units_per_home=rates.units_per_home.get(there.code),
        tip=data["tip"],
    )


def _setting() -> tuple[dict[str, CountryCurrency], dict[str, Currency]]:
    places = _places()
    return places, {link.currency.code: link.currency for link in places.values()}


@require_GET
def bill_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """A bill with the local custom beside it. The sum stays in the address and nowhere else."""

    places, currencies = _setting()
    context: dict[str, object] = {"ready": len(currencies) > 1}
    status = 200
    if context["ready"]:
        form = _form(request, places, currencies)
        valid = form.is_valid()
        query = request.GET
        asked = bool(query.get("amount", "").strip())
        named = form.cleaned_data.get("country")
        if valid:
            context["bill"] = _component(
                form, places, currencies, gateway_factory=latest_gateway_factory
            )
        # An empty sum while the page is being filled in is not a mistake yet.
        elif (
            asked or set(form.errors) != {"amount"} or ("amount" in query and not is_htmx(request))
        ):
            status = 422
            context["problems"] = [
                (form[name], error) for name, errors in form.errors.items() for error in errors
            ]
        context["form"] = form
        if named:
            country: Country = places[named].country
            habit = tip_habit(named)
            profile = CulturalProfile.objects.filter(country=country, is_published=True).first()
            chosen = form.cleaned_data.get("tip", habit.start)
            context |= {
                "custom": build_custom_component(country, profile, habit),
                "tips": tip_choices(habit, chosen),
                "there_code": places[named].currency.code,
                "tip_for": named,
            }
    return render(request, "pages/bill.html", context, status=status)


@require_GET
def bill_to_show_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """One number across the whole screen, for the person who brought the bill."""

    places, currencies = _setting()
    form = _form(request, places, currencies) if len(currencies) > 1 else None
    if form is None or not form.is_valid():
        return redirect("bill")
    bill = _component(form, places, currencies, gateway_factory=latest_gateway_factory)
    return render(request, "pages/bill_to_show.html", {"bill": bill})
