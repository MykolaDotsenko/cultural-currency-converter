from __future__ import annotations

import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse
from django.utils import translation
from django.views.decorators.http import require_GET

from apps.common.language import address_in

_PWA_THEME_COLOR = "#f5f2eb"
_PWA_BACKGROUND_COLOR = "#f5f2eb"


@require_GET
def web_app_manifest(request: HttpRequest) -> HttpResponse:
    """Return a stable same-origin install manifest with no user-specific state."""

    payload = {
        "id": "/",
        "name": "Cultural Currency Converter",
        "short_name": "Cultural Currency Converter",
        "description": "Reference currency conversion with reviewed local money context.",
        "start_url": reverse("converter"),
        "scope": "/",
        "display": "standalone",
        "background_color": _PWA_BACKGROUND_COLOR,
        "theme_color": _PWA_THEME_COLOR,
        "icons": [
            {
                "src": static("pwa/icon-192.png"),
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": static("pwa/icon-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable",
            },
        ],
        "shortcuts": [
            {
                "name": "Convert",
                "short_name": "Convert",
                "url": reverse("converter"),
            },
            {
                "name": "Explore",
                "short_name": "Explore",
                "url": reverse("explore"),
            },
        ],
    }
    response = HttpResponse(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=True),
        content_type="application/manifest+json",
    )
    response["Cache-Control"] = "public, max-age=3600"
    return response


@require_GET
def favicon(request: HttpRequest) -> HttpResponse:
    """Serve the site icon at the address every browser and link preview tries by convention."""

    path = finders.find("pwa/icon-192.png")
    if path is None:
        raise Http404
    response = HttpResponse(Path(path).read_bytes(), content_type="image/png")
    response["Cache-Control"] = "public, max-age=86400"
    return response


def _site_version() -> str:
    """One word for the files a browser may keep: another build, another word."""

    parts = [
        Path(settings.BASE_DIR) / "templates" / "pwa" / "service_worker.js",
        Path(settings.BASE_DIR) / "templates" / "components" / "shell" / "plain_page_style.html",
        Path(settings.BASE_DIR) / "static" / "pwa" / "offline-shell.js",
        Path(settings.BASE_DIR) / "static" / "pwa" / "pocket-guide.js",
        Path(settings.VITE_MANIFEST_PATH),
    ]
    digest = hashlib.sha256()
    for path in parts:
        digest.update(path.read_bytes() if path.is_file() else b"")
    for language, _name in settings.LANGUAGES:
        with translation.override(language):
            digest.update(render_to_string("pwa/offline.html").encode())
    return digest.hexdigest()[:12]


@require_GET
def service_worker(request: HttpRequest) -> HttpResponse:
    """Serve the root-scoped service worker without routing it through static storage."""

    body = render_to_string(
        "pwa/service_worker.js",
        {
            "offline_url": reverse("offline_shell"),
            "ukrainian_offline_url": address_in(reverse("offline_shell"), "uk"),
            "static_url": settings.STATIC_URL,
            "cache_version": _site_version(),
        },
        request=request,
    )
    response = HttpResponse(body, content_type="text/javascript; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@require_GET
def offline_shell(request: HttpRequest) -> HttpResponse:
    """Return a public, generic offline shell that intentionally contains no account data."""

    response = render(request, "pwa/offline.html")
    response["Cache-Control"] = "public, max-age=300"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
