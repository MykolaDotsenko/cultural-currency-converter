"""Trips an anonymous traveller keeps in one browser.

The server signs what was already shown on the result: the conversion, its rate and the destination.
The browser stores only that signed text, and the server keeps no copy. Signing means a trip moved
to an account later still carries a rate this service really published on that day.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from django.core import signing

from apps.exchange.budget_snapshot import (
    BudgetContextTokenError,
    TrustedBudgetContextSnapshot,
    load_budget_context_snapshot_token,
)

MAX_DEVICE_TRIPS = 10
MAX_DEVICE_TRIP_TOKEN_LENGTH = 6000

_TOKEN_SALT = "travel.device-trip:v1"
_TITLE_LENGTH = 120
# The inner snapshot is short-lived while it is an offer. Once a trip is kept, the outer signature
# vouches for it, and a plan made years ahead must still open.
_KEPT_SNAPSHOT_MAX_AGE = 10 * 365 * 24 * 60 * 60


class DeviceTripTokenError(ValueError):
    """Raised when a browser-held trip cannot be trusted."""


@dataclass(frozen=True, slots=True)
class DeviceTrip:
    trip_id: UUID
    title: str
    start_date: date | None
    end_date: date | None
    snapshot: TrustedBudgetContextSnapshot
    # Zero when the trip was kept without a length.
    days: int = 0
    people: int = 1


def build_device_trip_token(
    context_token: str,
    *,
    title: str,
    start_date: date | None,
    end_date: date | None,
    days: int = 0,
    people: int = 1,
) -> tuple[UUID, str]:
    """Sign a trip for the browser. The offered snapshot must still be fresh at this moment."""

    try:
        snapshot = load_budget_context_snapshot_token(context_token)
    except BudgetContextTokenError as exc:
        raise DeviceTripTokenError("The conversion is no longer valid.") from exc
    if not snapshot.destination_country_code:
        raise DeviceTripTokenError("A trip needs a destination country.")

    trip_id = uuid4()
    token = signing.dumps(
        {
            "v": 1,
            "id": str(trip_id),
            "context": context_token,
            "title": title,
            "start": start_date.isoformat() if start_date else None,
            "end": end_date.isoformat() if end_date else None,
            "days": days,
            "people": people,
        },
        salt=_TOKEN_SALT,
        compress=True,
    )
    if len(token) > MAX_DEVICE_TRIP_TOKEN_LENGTH:
        raise DeviceTripTokenError("The trip is too large to keep in this browser.")
    return trip_id, token


def load_device_trip_token(token: Any) -> DeviceTrip:
    if not isinstance(token, str) or not 0 < len(token) <= MAX_DEVICE_TRIP_TOKEN_LENGTH:
        raise DeviceTripTokenError("The trip is missing or too large.")
    try:
        payload = signing.loads(token, salt=_TOKEN_SALT)
        if payload["v"] != 1:
            raise DeviceTripTokenError("The trip version is unsupported.")
        title = payload["title"]
        start, end = payload["start"], payload["end"]
        trip = DeviceTrip(
            trip_id=UUID(payload["id"]),
            title=title,
            start_date=date.fromisoformat(start) if start else None,
            end_date=date.fromisoformat(end) if end else None,
            snapshot=load_budget_context_snapshot_token(
                payload["context"], max_age=_KEPT_SNAPSHOT_MAX_AGE
            ),
            # Trips kept by an older version hold neither.
            days=int(payload.get("days", 0)),
            people=int(payload.get("people", 1)),
        )
    except (signing.BadSignature, BudgetContextTokenError, KeyError, TypeError, ValueError) as exc:
        raise DeviceTripTokenError("The trip cannot be read.") from exc
    if not isinstance(title, str) or len(title) > _TITLE_LENGTH:
        raise DeviceTripTokenError("The trip title is invalid.")
    return trip
