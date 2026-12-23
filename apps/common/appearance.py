"""A light or dark page: the device decides until a person chooses."""

from __future__ import annotations

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

THEME_COOKIE = "theme"
THEMES = ("light", "dark")
_ONE_YEAR = 60 * 60 * 24 * 365


def chosen_theme(request: HttpRequest) -> str:
    """Return the theme this browser asked for, or nothing when the device decides."""

    theme = request.COOKIES.get(THEME_COOKIE, "")
    return theme if theme in THEMES else ""


def appearance(request: HttpRequest) -> dict[str, str]:
    """Let the first byte of a page carry its theme, so it never flashes the other one."""

    return {"chosen_theme": chosen_theme(request)}


@require_POST
def set_appearance(request: HttpRequest) -> HttpResponse:
    """Remember the choice in this browser. Scripts do the same without a request."""

    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        target = "/"
    response = HttpResponseRedirect(target)
    theme = request.POST.get("theme", "")
    if theme in THEMES:
        # Readable by scripts on purpose: it holds one word about colours and nothing about a person.
        response.set_cookie(
            THEME_COOKIE,
            theme,
            max_age=_ONE_YEAR,
            samesite="Lax",
            secure=settings.SESSION_COOKIE_SECURE,
        )
    else:
        response.delete_cookie(THEME_COOKIE, samesite="Lax")
    return response
