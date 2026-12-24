from __future__ import annotations

from urllib.parse import urlencode

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.security import PRIVATE_ADDRESS_POLICY
from apps.countries.share_picture import draw_share_picture, picture_response
from apps.exchange.share_presentation import (
    build_conversion_share_card,
    build_conversion_share_picture,
)
from apps.exchange.share_snapshot import ConversionShareTokenError, load_conversion_share_token
from apps.measurement.counting import note_share_page


def _share_snapshot(request: HttpRequest):
    token = str(request.GET.get("snapshot") or "")
    try:
        snapshot = load_conversion_share_token(token)
    except ConversionShareTokenError as exc:
        raise Http404("Shared conversion snapshot is invalid.") from exc
    return token, snapshot


def private_share_headers(response: HttpResponse) -> HttpResponse:
    response["Cache-Control"] = "private, no-store"
    response["Pragma"] = "no-cache"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = PRIVATE_ADDRESS_POLICY
    return response


def _picture_name(snapshot) -> str:
    pair = f"{snapshot.base_currency}-{snapshot.quote_currency}".lower()
    return f"cultural-currency-{pair}.jpg"


@require_GET
def conversion_share_card_view(request: HttpRequest) -> HttpResponse:
    token, snapshot = _share_snapshot(request)
    note_share_page(request)
    card = build_conversion_share_card(snapshot)
    query = urlencode({"snapshot": token})
    relative_share_url = f"{reverse('share_conversion_card')}?{query}"
    picture_url = f"{reverse('share_conversion_card_picture')}?{query}"

    response = render(
        request,
        "pages/share_card.html",
        {
            "share_card": card,
            "share_url": request.build_absolute_uri(relative_share_url),
            "picture_url": picture_url,
            "picture_name": _picture_name(snapshot),
            "privacy_note": _(
                "The link holds only the sum, the rate and its date. It says nothing about you."
            ),
            "social_preview": {
                "url": request.build_absolute_uri(picture_url),
                "alt": card.description,
            },
        },
    )
    return private_share_headers(response)


@require_GET
def conversion_share_card_picture_view(request: HttpRequest) -> HttpResponse:
    _token, snapshot = _share_snapshot(request)
    picture = build_conversion_share_picture(build_conversion_share_card(snapshot))
    return private_share_headers(
        picture_response(draw_share_picture(picture), _picture_name(snapshot), private=True)
    )
