"""How often something useful happened on one day. No row can say who, where or how much."""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy


class Event(models.TextChoices):
    """The whole list. An action that is not here cannot be counted."""

    VISIT = "visit", gettext_lazy("Visits")
    FIRST_CONVERSION = "first_conversion", gettext_lazy("First conversions of a visit")
    GUIDE = "guide", gettext_lazy("Country and city guides opened")
    COMPARISON = "comparison", gettext_lazy("Comparisons of two places")
    THEN_AND_NOW = "then_and_now", gettext_lazy("Answers about another year")
    TRIP_SAVED = "trip_saved", gettext_lazy("Trips and sums saved to an account")
    TRIP_KEPT = "trip_kept", gettext_lazy("Trips kept on the device")
    TRIP_BEFORE = "trip_before", gettext_lazy("Saved trips opened again before departure")
    TRIP_DURING = "trip_during", gettext_lazy("Saved trips opened during the trip")
    TRIP_AGAIN = "trip_again", gettext_lazy("Other saved plans opened again")
    AI_ANSWER = "ai_answer", gettext_lazy("AI explanations")
    SHARE_MADE = "share_made", gettext_lazy("Pictures to share prepared")
    SHARE_OPENED = "share_opened", gettext_lazy("Shared links opened")


class DailyCount(models.Model):
    """One event on one day and a number. These three fields are everything we keep."""

    day = models.DateField()
    event = models.CharField(max_length=20, choices=Event.choices)
    total = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("-day", "event")
        constraints = [
            models.UniqueConstraint(fields=("day", "event"), name="one_count_per_day_and_event"),
            models.CheckConstraint(
                condition=models.Q(event__in=Event.values), name="daily_count_known_event"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.day}: {self.event} {self.total}"
