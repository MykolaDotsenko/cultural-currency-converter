from __future__ import annotations

from datetime import UTC, datetime

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.measurement.counting import KEEP_DAYS, OPT_OUT_COOKIE, asked_not_to_be_counted
from apps.measurement.models import Event
from apps.measurement.report import ENOUGH_TO_DIVIDE, PERIODS, Ratio, build_report

_ONE_YEAR = 60 * 60 * 24 * 365
_CHART_WIDTH, _CHART_HEIGHT = 720, 160


@never_cache
@require_GET
def privacy(request: HttpRequest) -> HttpResponse:
    """What this installation really keeps: the text follows its settings."""

    return render(
        request,
        "pages/privacy.html",
        {
            "counting": settings.PRODUCT_MEASUREMENT_ENABLED,
            "counted_events": Event.labels,
            "keep_days": KEEP_DAYS,
            "not_counted": asked_not_to_be_counted(request),
            "chose_not_to_be_counted": request.COOKIES.get(OPT_OUT_COOKIE) == "1",
            "uses_ai": settings.AI_RUNTIME_EXPLANATION_ENABLED,
            "reads_photos": settings.AI_CAMERA_EXTRACTION_ENABLED,
            "sends_mail": settings.ACCOUNT_EMAIL_VERIFICATION_ENABLED,
            "contact": settings.PRIVACY_CONTACT,
        },
    )


@require_POST
def set_counting(request: HttpRequest) -> HttpResponse:
    """Keep the choice in this browser: one digit that names nobody."""

    response = redirect(f"{reverse('privacy')}#counting")
    if request.POST.get("count") == "no":
        response.set_cookie(
            OPT_OUT_COOKIE,
            "1",
            max_age=_ONE_YEAR,
            samesite="Lax",
            secure=settings.SESSION_COOKIE_SECURE,
            httponly=True,
        )
    else:
        response.delete_cookie(OPT_OUT_COOKIE, samesite="Lax")
    return response


def _may_read(request: HttpRequest) -> bool:
    user = request.user
    return user.is_authenticated and (
        user.is_staff or user.get_username() in settings.PRODUCT_MEASUREMENT_READERS
    )


def _figure(title: str, ratio: Ratio, meaning: str) -> dict[str, object]:
    return {"title": title, "ratio": ratio, "meaning": meaning}


@never_cache
@require_GET
def measurement(request: HttpRequest) -> HttpResponse:
    """One page for the owner. Everyone else is told that there is no such page."""

    if not _may_read(request):
        raise Http404("No such page.")
    asked = request.GET.get("days", "")
    days = int(asked) if asked in {str(period) for period in PERIODS} else 28
    report = build_report(today=datetime.now(UTC).date(), days=days)
    most = max((total for _day, total in report.visits), default=0)
    step = _CHART_WIDTH / days
    bars = [
        {
            "day": day,
            "total": total,
            "x": round(index * step, 2),
            "y": _CHART_HEIGHT - round(_CHART_HEIGHT * total / most) if most else _CHART_HEIGHT,
            "height": round(_CHART_HEIGHT * total / most) if most else 0,
        }
        for index, (day, total) in enumerate(report.visits)
    ]
    response = render(
        request,
        "pages/measurement.html",
        {
            "report": report,
            "days": days,
            "periods": PERIODS,
            "enabled": settings.PRODUCT_MEASUREMENT_ENABLED,
            "enough": ENOUGH_TO_DIVIDE,
            "figures": [
                _figure(
                    _("Start"),
                    report.activation,
                    _("first conversions for every 100 visits"),
                ),
                _figure(
                    _("Saving"), report.saving, _("saved trips for every 100 first conversions")
                ),
                _figure(
                    _("Come back"),
                    report.trip_return,
                    _("returns to a plan for every 100 saved to an account"),
                ),
            ],
            "rows": [
                {
                    "label": event.label,
                    "total": report.totals[event],
                    "before": report.before[event],
                }
                for event in Event
            ],
            "bars": bars,
            "most": most,
            "bar_width": round(step * 0.78, 2),
            "column_width": round(step, 2),
            "chart_width": _CHART_WIDTH,
            "chart_height": _CHART_HEIGHT,
        },
    )
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
