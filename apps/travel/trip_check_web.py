"""One screen before a trip: what changed since it was saved, and what is left to do."""

from __future__ import annotations

import logging

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.travel.models import SavedScenario, SavedScenarioKind
from apps.travel.trip_check_presentation import build_trip_check

logger = logging.getLogger("cultural_currency.travel")


@login_required
@never_cache
@require_GET
def trip_check(request: HttpRequest, scenario_id: int) -> HttpResponse:
    scenario = get_object_or_404(
        SavedScenario.objects.filter(user=request.user, destination_country__isnull=False)
        .exclude(kind=SavedScenarioKind.SHOPPING)
        .select_related(
            "source_currency", "destination_currency", "destination_country", "destination_city"
        )
        .prefetch_related("budget_items", "spend_entries", "observations"),
        pk=scenario_id,
    )

    def log_missing(name: str, error: Exception) -> None:
        logger.warning(
            "trip_check_part_unavailable",
            extra={
                "scenario_id": scenario.pk,
                "part": name,
                "error_code": error.__class__.__name__,
            },
        )

    response = render(
        request,
        "travel/trip_check.html",
        {
            "scenario": scenario,
            "check": build_trip_check(scenario, as_of=timezone.localdate(), on_error=log_missing),
        },
    )
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
