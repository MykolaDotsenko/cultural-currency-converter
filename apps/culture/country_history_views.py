from __future__ import annotations

from django.http import Http404, HttpRequest, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.country_text import in_place
from apps.culture.country_history import build_country_history, country_history_url
from apps.culture.link_pictures import landmark_picture_url
from apps.culture.money_history import MONEY_COUNTRIES


@require_GET
def country_history(request: HttpRequest, country_code: str) -> HttpResponse:
    country = MONEY_COUNTRIES.get(country_code.upper())
    if country is None:
        raise Http404("We hold no yearly record for this country.")
    if country_code != country.iso2:
        return HttpResponsePermanentRedirect(country_history_url(country.iso2))
    history = build_country_history(country)
    context: dict[str, object] = {"history": history, "theme": history["theme"]}
    if history["scene"]:
        context["social_preview"] = {
            "url": request.build_absolute_uri(
                landmark_picture_url(country.iso2, int(history["lead"]["year"]))
            ),
            "alt": _("What money was worth %(place)s") % {"place": in_place(country.place)},
        }
    return render(request, "pages/country_history.html", context)
