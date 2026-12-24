"""What a person sees when an address is wrong or something breaks."""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone, translation

from apps.common.language import address_in, split_language
from apps.countries.scene_presentation import landmark_of_the_day


def page_not_found(request: HttpRequest, exception: Exception) -> HttpResponse:
    """A wrong address keeps the site around it, with three ways on."""

    return render(
        request, "404.html", {"scene": landmark_of_the_day(timezone.localdate())}, status=404
    )


def server_error(request: HttpRequest) -> HttpResponse:
    """A failure page that needs no database, no session and none of the built files."""

    language, _path = split_language(request.path)
    request.is_plain_page = True  # type: ignore[attr-defined]
    with translation.override(language):
        html = render_to_string(
            "500.html", {"page_language": language, "home_url": address_in("/", language)}
        )
    response = HttpResponse(html, status=500)
    response["Cache-Control"] = "no-store"
    return response
