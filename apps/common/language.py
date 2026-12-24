"""The language of a page lives in its address: `/explore/` is English, `/uk/explore/` Ukrainian.

An address says everything, so a shared link opens in the language it was sent in and caches need
no extra rule. A cookie only remembers which language to open the start page in.
"""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urlsplit, urlunsplit

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.utils.cache import patch_vary_headers
from django.utils.translation import get_language

LANGUAGE_COOKIE = "language"
_ONE_YEAR = 60 * 60 * 24 * 365
_DEFAULT = settings.LANGUAGE_CODE
_PREFIXED = tuple(code for code, _name in settings.LANGUAGES if code != _DEFAULT)


def split_language(path: str) -> tuple[str, str]:
    """Return the language of an address and the same address in the default language."""

    for code in _PREFIXED:
        if path == f"/{code}" or path.startswith(f"/{code}/"):
            return code, path[len(code) + 1 :] or "/"
    return _DEFAULT, path


def address_in(address: str, language: str) -> str:
    """The same page of this site in another language. The query stays."""

    parts = urlsplit(address)
    _code, path = split_language(parts.path)
    prefix = "" if language == _DEFAULT else f"/{language}"
    return urlunsplit(parts._replace(path=prefix + path))


def page_language() -> str:
    """The active language, always one that the site offers."""

    active = (get_language() or _DEFAULT).split("-")[0]
    return active if active in dict(settings.LANGUAGES) else _DEFAULT


def language_choices(request: HttpRequest) -> dict[str, object]:
    """What the header needs to offer this very page in another language."""

    current = page_language()
    # An answer to a sent form has no address of its own to open again.
    here = request.get_full_path() if request.method == "GET" else split_language(request.path)[1]
    return {
        "page_language": current,
        "other_languages": [
            {
                "code": code,
                "name": name,
                "url": address_in(here, code),
                "prefix": address_in("/", code).rstrip("/"),
            }
            for code, name in settings.LANGUAGES
            if code != current
        ],
    }


class RememberLanguageMiddleware:
    """Open the bare start page in the language this browser read last."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        # Only opening a page counts. Pictures, fragments and forms follow the page around them.
        if request.method != "GET" or request.headers.get("Sec-Fetch-Dest") != "document":
            return self.get_response(request)
        remembered = request.COOKIES.get(LANGUAGE_COOKIE, "")
        inside = request.headers.get("Sec-Fetch-Site") == "same-origin"
        if request.path == "/" and not request.GET and not inside and remembered in _PREFIXED:
            response: HttpResponse = HttpResponseRedirect(address_in("/", remembered))
            patch_vary_headers(response, ["Cookie", "Sec-Fetch-Site"])
            response["Cache-Control"] = "private, no-store"
            return response

        response = self.get_response(request)
        language, _path = split_language(request.path)
        # A link from elsewhere in the default language says nothing about the reader.
        chosen = language != _DEFAULT or (inside and remembered != "")
        if chosen and remembered != language and response.status_code == 200:
            response.set_cookie(
                LANGUAGE_COOKIE,
                language,
                max_age=_ONE_YEAR,
                samesite="Lax",
                secure=settings.SESSION_COOKIE_SECURE,
                httponly=True,
            )
        return response
