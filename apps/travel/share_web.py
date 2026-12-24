from __future__ import annotations

from urllib.parse import urlencode

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.security import PRIVATE_ADDRESS_POLICY
from apps.countries.share_picture import draw_share_picture, picture_response
from apps.culture.trip_in_year_presentation import country_using, trip_in_year_link
from apps.measurement.counting import note_share_page
from apps.travel.models import SavedScenarioKind
from apps.travel.share_presentation import build_scenario_share_card, build_scenario_share_picture
from apps.travel.share_snapshot import ScenarioShareTokenError, load_scenario_share_token


def _share_snapshot(request: HttpRequest):
    token = str(request.GET.get("snapshot") or "")
    try:
        snapshot = load_scenario_share_token(token)
    except ScenarioShareTokenError as exc:
        raise Http404("Shared travel-money snapshot is invalid.") from exc
    return token, snapshot


def _private_share_headers(response: HttpResponse) -> HttpResponse:
    response["Cache-Control"] = "private, no-store"
    response["Pragma"] = "no-cache"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = PRIVATE_ADDRESS_POLICY
    return response


def _picture_name(snapshot) -> str:
    pair = f"{snapshot.base_currency}-{snapshot.quote_currency}".lower()
    return f"cultural-currency-{pair}-trip.jpg"


@require_GET
def scenario_share_card(request: HttpRequest) -> HttpResponse:
    token, snapshot = _share_snapshot(request)
    note_share_page(request)
    card = build_scenario_share_card(snapshot)
    query = urlencode({"snapshot": token})
    relative_share_url = f"{reverse('share_scenario_card')}?{query}"
    picture_url = f"{reverse('share_scenario_card_picture')}?{query}"

    response = render(
        request,
        "pages/share_card.html",
        {
            "share_card": card,
            "share_url": request.build_absolute_uri(relative_share_url),
            "picture_url": picture_url,
            "picture_name": _picture_name(snapshot),
            "privacy_note": _(
                "The link holds only the sum, the rate and the place. Your name, dates and spending stay private."
            ),
            "social_preview": {
                "url": request.build_absolute_uri(picture_url),
                "alt": card.description,
            },
            # The snapshot holds money only, so a shared currency such as the euro gives no link.
            "year_trip": None
            if snapshot.kind == SavedScenarioKind.SHOPPING
            else trip_in_year_link(
                home=country_using(snapshot.base_currency),
                there=country_using(snapshot.quote_currency),
                currency_code=snapshot.base_currency,
                amount=snapshot.input_amount,
            ),
        },
    )
    return _private_share_headers(response)


@require_GET
def scenario_share_card_picture(request: HttpRequest) -> HttpResponse:
    _token, snapshot = _share_snapshot(request)
    picture = build_scenario_share_picture(build_scenario_share_card(snapshot))
    return _private_share_headers(
        picture_response(draw_share_picture(picture), _picture_name(snapshot), private=True)
    )
