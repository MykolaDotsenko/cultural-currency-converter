from __future__ import annotations

from collections.abc import Sequence
from urllib.parse import urlencode

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from apps.countries.share_picture import draw_places_picture, picture_response
from apps.exchange.forms import DestinationComparisonForm, SameAmountDestinationsForm
from apps.exchange.places_share_presentation import (
    build_places_picture,
    build_places_share_card,
)
from apps.exchange.places_share_snapshot import (
    PlacesShareSnapshot,
    PlacesShareTokenError,
    PlaceToShare,
    load_places_share_token,
    share_token_or_blank,
)
from apps.exchange.web.share import private_share_headers
from apps.measurement.counting import note_share_page

PICTURE_NAME = "cultural-currency-places.jpg"


def places_share_url(places: Sequence[PlaceToShare], *, source_minor_units: int) -> str:
    token = share_token_or_blank(places, source_minor_units=source_minor_units)
    return f"{reverse('share_places_card')}?{urlencode({'snapshot': token})}" if token else ""


def _snapshot(request: HttpRequest) -> tuple[str, PlacesShareSnapshot]:
    token = str(request.GET.get("snapshot") or "")
    try:
        return token, load_places_share_token(token)
    except PlacesShareTokenError as exc:
        raise Http404("The shared comparison is not valid.") from exc


def _fresh_comparison(snapshot: PlacesShareSnapshot) -> dict[str, object]:
    """The same question asked again today, with nothing about the person who sent it."""

    initial: dict[str, object] = {
        "amount": format(snapshot.amount, "f"),
        "source_currency": snapshot.currency,
    }
    tokens = [place.token for place in snapshot.places]
    if len(tokens) == 2:
        comparison = DestinationComparisonForm(
            initial={**initial, "left_destination": tokens[0], "right_destination": tokens[1]}
        )
        return {
            "action": reverse("destination_comparison"),
            "fields": [field.as_hidden() for field in comparison],
        }
    across = SameAmountDestinationsForm(initial={**initial, "destinations": tokens})
    return {
        "action": reverse("same_amount_destinations"),
        "fields": [field.as_hidden() for field in across],
    }


@require_GET
def places_share_card_view(request: HttpRequest) -> HttpResponse:
    token, snapshot = _snapshot(request)
    note_share_page(request)
    card = build_places_share_card(snapshot)
    query = urlencode({"snapshot": token})
    picture_url = f"{reverse('share_places_card_picture')}?{query}"
    response = render(
        request,
        "pages/share_places.html",
        {
            "card": card,
            "fresh": _fresh_comparison(snapshot),
            "share_url": request.build_absolute_uri(f"{reverse('share_places_card')}?{query}"),
            "picture_url": picture_url,
            "picture_name": PICTURE_NAME,
            "social_preview": {
                "url": request.build_absolute_uri(picture_url),
                "alt": f"{card.question} {card.description}",
            },
        },
    )
    return private_share_headers(response)


@require_GET
def places_share_card_picture_view(request: HttpRequest) -> HttpResponse:
    _token, snapshot = _snapshot(request)
    picture = build_places_picture(build_places_share_card(snapshot))
    return private_share_headers(
        picture_response(draw_places_picture(picture), PICTURE_NAME, private=True)
    )
