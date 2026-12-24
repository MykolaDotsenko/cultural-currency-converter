"""The owner's page for choosing a trip's cover, and the cover itself as a picture."""

from __future__ import annotations

from typing import ClassVar

from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from apps.common.data_text import local_text
from apps.countries.place_photos import PlacePhoto, chosen_photo, place_photos
from apps.countries.share_picture import draw_cover_poster, picture_response
from apps.countries.theme_profiles import country_theme_key
from apps.exchange.web.common import is_htmx
from apps.travel.models import SavedScenario, SavedScenarioKind
from apps.travel.trip_cover import build_trip_cover, cover_place, cover_title


class TripCoverForm(forms.ModelForm):
    class Meta:
        model = SavedScenario
        fields = ("cover_photo", "title", "cover_shows_amount")
        labels: ClassVar[dict[str, str]] = {
            "title": gettext_lazy("Name of the trip"),
            "cover_shows_amount": gettext_lazy("Show my budget on the cover"),
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "title": forms.TextInput(
                attrs={"class": "qa-text-input", "autocomplete": "off", "maxlength": "120"}
            ),
        }

    def __init__(self, *args, photos: tuple[PlacePhoto, ...], **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cover_photo"] = forms.ChoiceField(
            choices=[(photo.key, local_text(photo.title)) for photo in photos]
        )


def _place_of(scenario: SavedScenario) -> tuple[str, str]:
    assert scenario.destination_country is not None
    city = scenario.destination_city
    return scenario.destination_country.iso2, city.slug if city is not None else ""


def _owned_trip(request: HttpRequest, scenario_id: int, *, lock: bool = False) -> SavedScenario:
    owned = SavedScenario.objects.filter(
        user=request.user, destination_country__isnull=False
    ).exclude(kind=SavedScenarioKind.SHOPPING)
    if lock:
        get_object_or_404(owned.select_for_update(), pk=scenario_id)
    return get_object_or_404(
        owned.select_related(
            "source_currency", "destination_currency", "destination_country", "destination_city"
        ).prefetch_related("observations"),
        pk=scenario_id,
    )


def _render(
    request: HttpRequest,
    scenario: SavedScenario,
    *,
    form: TripCoverForm | None = None,
    status_text: str = "",
    status: int = 200,
) -> HttpResponse:
    country_code, city_slug = _place_of(scenario)
    photos = place_photos(country_code, city_slug)
    photo = chosen_photo(country_code, city_slug, scenario.cover_photo)
    if photo is None:
        raise Http404("There is no photograph for this place yet.")
    form = form or TripCoverForm(
        instance=scenario, photos=photos, initial={"cover_photo": photo.key}
    )
    version = scenario.updated_at.isoformat()
    title, whole_title = cover_title(scenario)
    response = render(
        request,
        "travel/trip_cover.html",
        {
            "scenario": scenario,
            "form": form,
            "photos": photos,
            "chosen": photo,
            "place": cover_place(scenario),
            "cover_title": title,
            "title_left_out": not whole_title,
            "theme": country_theme_key(country_code),
            "version": version,
            # The version makes the browser fetch the picture again after a change.
            "picture_url": (
                f"{reverse('trip_cover_picture', args=(scenario.pk,))}"
                f"?v={int(scenario.updated_at.timestamp() * 1000)}"
            ),
            "picture_name": f"trip-cover-{country_code.lower()}.jpg",
            "status_text": status_text,
        },
        status=status,
    )
    patch_vary_headers(response, ["HX-Request"])
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def trip_cover(request: HttpRequest, scenario_id: int) -> HttpResponse:
    if request.method == "GET":
        return _render(request, _owned_trip(request, scenario_id))

    with transaction.atomic():
        scenario = _owned_trip(request, scenario_id, lock=True)
        if request.POST.get("version", "") != scenario.updated_at.isoformat():
            return _render(
                request,
                scenario,
                status_text=_("This trip changed in another tab. Here is the latest version."),
                status=200 if is_htmx(request) else 409,
            )
        form = TripCoverForm(
            request.POST, instance=scenario, photos=place_photos(*_place_of(scenario))
        )
        if not form.is_valid():
            scenario.refresh_from_db(fields=["title", "cover_photo", "cover_shows_amount"])
            return _render(request, scenario, form=form, status=422)
        form.save(commit=False).save(
            update_fields=["cover_photo", "title", "cover_shows_amount", "updated_at"]
        )
    if is_htmx(request):
        return _render(request, scenario, status_text=_("Saved. The cover is up to date."))
    return redirect("trip_cover", scenario_id=scenario.pk)


@login_required
@never_cache
@require_GET
def trip_cover_picture(request: HttpRequest, scenario_id: int) -> HttpResponse:
    scenario = _owned_trip(request, scenario_id)
    country_code, city_slug = _place_of(scenario)
    photo = chosen_photo(country_code, city_slug, scenario.cover_photo)
    if photo is None:
        raise Http404("There is no photograph for this place yet.")
    body = draw_cover_poster(build_trip_cover(scenario, photo))
    return picture_response(body, f"trip-cover-{country_code.lower()}.jpg", private=True)
