"""Per-person abuse budget for provider-backed AI explanations and Camera scans.

Signed-in people are counted by account, so a shared office or proxy address never spends
somebody else's budget. Everyone else is counted by the same verified origin as the public API.
Only an HMAC identifier and a counter reach the cache, and the counter expires with its window.
"""

from __future__ import annotations

import hmac
import logging
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.exchange.api_quota import client_address

logger = logging.getLogger("cultural_currency.security")

_WINDOW_SECONDS = 10 * 60


class AIQuotaSurface(StrEnum):
    EXPLANATION = "explanation"
    CAMERA = "camera"


_LIMITS = {
    AIQuotaSurface.EXPLANATION: 30,
    AIQuotaSurface.CAMERA: 12,
}


@dataclass(frozen=True, slots=True)
class AIQuotaRefusal:
    """Why no provider call may be made, in words a person can act on."""

    status: int
    retry_after: int
    title: str
    detail: str


def _person_token(request: HttpRequest) -> str:
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        identity = f"account:{user.pk}"
    else:
        identity = f"origin:{client_address(request)}"
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"), identity.encode("utf-8"), sha256
    ).hexdigest()[:32]


def consume_ai_quota(request: HttpRequest, surface: AIQuotaSurface) -> AIQuotaRefusal | None:
    """Count one explicit AI action; return a refusal when it must not reach the provider.

    An unavailable shared cache fails closed: a paid provider is never called unmetered.
    """

    timestamp = int(timezone.now().timestamp())
    window = timestamp // _WINDOW_SECONDS
    retry_after = _WINDOW_SECONDS - (timestamp % _WINDOW_SECONDS)
    key = f"ai:quota:v1:{surface.value}:{window}:{_person_token(request)}"

    try:
        count = 1 if cache.add(key, 1, timeout=_WINDOW_SECONDS + 30) else cache.incr(key)
    except Exception:
        logger.warning("ai_quota_unavailable", exc_info=True)
        return AIQuotaRefusal(
            status=503,
            retry_after=60,
            title=_("This optional AI step is paused for a moment."),
            detail=_("Your numbers are not affected. Try again in about a minute."),
        )

    if count <= _LIMITS[surface]:
        return None

    minutes = max(1, -(-retry_after // 60))
    return AIQuotaRefusal(
        status=429,
        retry_after=retry_after,
        title=_("You have reached the limit for now."),
        detail=ngettext(
            "Your numbers are not affected. Try again in about %(count)s minute.",
            "Your numbers are not affected. Try again in about %(count)s minutes.",
            minutes,
        )
        % {"count": minutes},
    )
