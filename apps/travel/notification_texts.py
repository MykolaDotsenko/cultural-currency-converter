"""What each reminder is called, so a trip and the inbox say the same."""

from __future__ import annotations

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from apps.travel.models import ScenarioNotificationType

REMINDER_TEXTS: dict[str, tuple[Promise, Promise]] = {
    ScenarioNotificationType.PRE_TRIP: (
        _("Before you leave"),
        _("A nudge to check the rate again when your departure is close."),
    ),
    ScenarioNotificationType.CONTEXT_FRESHNESS: (
        _("When the saved rate gets old"),
        _("Before the trip, when the rate you keep needs a new check."),
    ),
    ScenarioNotificationType.RATE_ALERT: (
        _("When the rate moves"),
        _("When it differs from your saved rate by as much as you choose."),
    ),
}
