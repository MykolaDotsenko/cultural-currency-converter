from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.views.decorators.http import require_GET

from apps.culture.hourly_pay import load_hourly_pay
from apps.culture.money_history import load_money_history
from apps.exchange.city_prices import priced_cities, prices_by_city, resolve_city_token
from apps.exchange.forms import WorkingTimeForm
from apps.exchange.further import NOT_ALIKE, ORDERED_ITEMS
from apps.exchange.further_presentation import build_item_tabs, build_where_tabs
from apps.exchange.price_check import ITEMS_BY_KEY
from apps.exchange.web.common import is_htmx
from apps.exchange.web.usual_day import starting_home
from apps.exchange.working_time import work_for
from apps.exchange.working_time_presentation import build_working_time


@require_GET
def working_time_view(request: HttpRequest) -> HttpResponse:
    """How long people work for one thing where they live. It asks no provider for a rate."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    context: dict[str, object] = {"ready": len(cities) > 1}
    if not context["ready"]:
        return render(request, "pages/where_working_time.html", context)

    raw, asked = request.GET.get("home", ""), request.GET.get("item", "")
    home_token = (resolve_city_token(cities, raw) or raw) if raw else starting_home(request, cities)
    form = WorkingTimeForm(
        {
            "home": home_token,
            "item": ORDERED_ITEMS[0].key if not asked or asked in NOT_ALIKE else asked,
        },
        cities=cities,
    )
    context |= {
        "form": form,
        "items": build_item_tabs(str(form["item"].value() or "")),
        "tabs": build_where_tabs(
            "working_time", home=str(home_token or ""), item=str(form["item"].value() or "")
        ),
    }
    status, canonical = 200, ""
    if asked in NOT_ALIKE:
        context["asked_for"] = ITEMS_BY_KEY[asked].many
    if form.is_valid():
        item, home = ITEMS_BY_KEY[form.cleaned_data["item"]], cities[form.cleaned_data["home"]]
        table = load_hourly_pay()
        work = work_for(
            item,
            names={token: city.city.name for token, city in cities.items()},
            countries={token: city.city.country.iso2 for token, city in cities.items()},
            prices=prices_by_city(cities.values(), as_of=as_of),
            table=table,
            home=home.token,
        )
        where = build_working_time(
            item, work, home=home, cities=cities, table=table, history=load_money_history()
        )
        context |= {"where": where, "home_country": home.city.country.name}
        if where is not None:
            canonical = str(where["url"])
            context["share_url"] = request.build_absolute_uri(canonical)
    else:
        status = 422
    response = render(request, "pages/where_working_time.html", context, status=status)
    if canonical and is_htmx(request):
        response["HX-Push-Url"] = canonical
    patch_vary_headers(response, ["HX-Request"])
    return response
