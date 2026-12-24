"""What the notification page shows besides the messages: what is on, and where to turn more on."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from django.db.models import Q
from django.utils.functional import Promise

from apps.travel.models import SavedScenario, ScenarioNotificationPreference
from apps.travel.notification_texts import REMINDER_TEXTS

SUGGESTED_TRIPS = 3


@dataclass(frozen=True, slots=True)
class ActiveReminders:
    scenario: SavedScenario
    kinds: Sequence[Promise]


def active_reminders(user) -> tuple[ActiveReminders, ...]:
    """Every saved plan with a reminder that is on, once, with the names of its reminders."""

    kinds: dict[int, tuple[SavedScenario, list[Promise]]] = {}
    for preference in (
        ScenarioNotificationPreference.objects.filter(scenario__user=user, enabled=True)
        .select_related("scenario")
        .order_by("-scenario__updated_at", "scenario_id", "id")
    ):
        _, names = kinds.setdefault(preference.scenario_id, (preference.scenario, []))
        names.append(REMINDER_TEXTS[preference.notification_type][0])
    return tuple(ActiveReminders(scenario, tuple(names)) for scenario, names in kinds.values())


def plans_without_reminders(user, *, today: date) -> tuple[SavedScenario, ...]:
    """A few saved plans that are not over and have no reminder yet, the nearest trip first."""

    over = Q(travel_end_date__lt=today) | Q(
        travel_end_date__isnull=True, travel_start_date__lt=today
    )
    plans = SavedScenario.objects.filter(user=user).exclude(notification_preferences__enabled=True)
    dated = plans.filter(travel_start_date__isnull=False).exclude(over)
    undated = plans.filter(travel_start_date__isnull=True)
    return (
        *dated.order_by("travel_start_date", "id"),
        *undated.order_by("-updated_at", "id"),
    )[:SUGGESTED_TRIPS]
