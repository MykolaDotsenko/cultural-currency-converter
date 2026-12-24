from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from apps.accounts.ai_preferences import explanation_preferences
from apps.exchange.ai.intents import (
    ExplanationIntentError,
    ensure_explanation_intent_available,
    parse_explanation_intent,
)
from apps.exchange.ai_quota import AIQuotaSurface, consume_ai_quota
from apps.exchange.trusted_snapshot import (
    TrustedSnapshotTokenError,
    load_trusted_conversion_snapshot_token,
)
from apps.exchange.web.common import is_htmx
from apps.measurement.counting import note
from apps.measurement.models import Event


@require_http_methods(["POST"])
def conversion_explanation_view(
    request: HttpRequest,
    *,
    explanation_service_factory: Callable[[], Any],
) -> HttpResponse:
    if not settings.AI_RUNTIME_EXPLANATION_ENABLED:
        raise Http404("Runtime AI explanation is disabled.")

    token = request.POST.get("explanation_token", "")
    explanation = None
    explanation_error = None
    response_status = 200
    refusal = None

    try:
        snapshot = load_trusted_conversion_snapshot_token(token)
    except TrustedSnapshotTokenError:
        response_status = 422
        explanation_error = {
            "title": _("This explanation request is no longer valid."),
            "detail": _("Run the conversion again, then choose one of the suggested questions."),
        }
    else:
        try:
            intent = parse_explanation_intent(request.POST.get("prompt_id"))
            intent_spec = ensure_explanation_intent_available(
                intent,
                historical=snapshot.historical,
                stale=snapshot.stale,
            )
        except ExplanationIntentError:
            response_status = 422
            explanation_error = {
                "title": _("This explanation question is not available."),
                "detail": _("Choose one of the suggested questions for this conversion."),
            }
        else:
            refusal = consume_ai_quota(request, AIQuotaSurface.EXPLANATION)
            if refusal is None:
                service = explanation_service_factory()
                preferences = explanation_preferences(request.user)
                if preferences.locale == "en" and not preferences.focus_instruction_suffix:
                    delivery = service.explain(snapshot, intent=intent)
                else:
                    delivery = service.explain(
                        snapshot,
                        intent=intent,
                        locale=preferences.locale,
                        focus_instruction_suffix=preferences.focus_instruction_suffix,
                    )
                note(request, Event.AI_ANSWER)
                explanation = {
                    "result": delivery.result,
                    "cache_status": delivery.cache_status,
                    "question": intent_spec.question,
                }
            else:
                response_status = refusal.status
                explanation_error = {"title": refusal.title, "detail": refusal.detail}

    fragment = is_htmx(request)
    context = {
        "explanation": explanation,
        "explanation_error": explanation_error,
        "is_htmx_fragment": fragment,
    }
    template = (
        "components/converter/explanation.html" if fragment else "pages/conversion_explanation.html"
    )
    response = render(request, template, context, status=response_status)
    if refusal is not None:
        response["Retry-After"] = str(refusal.retry_after)
    patch_vary_headers(response, ["HX-Request"])
    return response
