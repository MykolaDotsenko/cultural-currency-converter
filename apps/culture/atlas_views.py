"""The money atlas: where the money of one country went further than it does now. No provider call."""

from __future__ import annotations

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.countries.share_picture import draw_share_picture, picture_response
from apps.culture.atlas import striking_year
from apps.culture.atlas_presentation import (
    TONES,
    atlas_key,
    build_atlas_component,
    build_atlas_picture,
)
from apps.culture.forms import MoneyAtlasForm
from apps.culture.money_history import MONEY_COUNTRIES

STARTING_HOME = "FI"


def _form(request: HttpRequest) -> MoneyAtlasForm:
    home = request.GET.get("home", "").strip().upper() or STARTING_HOME
    year = request.GET.get("year", "").strip()
    if not year and home in MONEY_COUNTRIES:
        year = str(striking_year(home))
    return MoneyAtlasForm({"home": home, "year": year})


@require_GET
def money_atlas(request: HttpRequest) -> HttpResponse:
    form = _form(request)
    context: dict[str, object] = {"form": form, "tones": TONES, "key": atlas_key()}
    status = 200
    if form.is_valid():
        atlas = build_atlas_component(form.cleaned_data["home"], form.cleaned_data["year"])
        context["atlas"] = atlas
        context["share_url"] = request.build_absolute_uri(str(atlas["url"]))
        if atlas["further"] or atlas["less"]:
            context["social_preview"] = {
                "url": request.build_absolute_uri(str(atlas["picture_url"])),
                "alt": atlas["headline"],
            }
        else:
            atlas["picture_url"] = ""
    else:
        status = 422
    return render(request, "pages/money_atlas.html", context, status=status)


@require_GET
def money_atlas_picture(request: HttpRequest) -> HttpResponse:
    form = _form(request)
    picture = (
        build_atlas_picture(form.cleaned_data["home"], form.cleaned_data["year"])
        if form.is_valid()
        else None
    )
    if picture is None:
        raise Http404("This year has no map.")
    return picture_response(draw_share_picture(picture), "money-atlas.jpg")
