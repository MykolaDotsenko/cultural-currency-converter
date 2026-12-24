from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext, override

from apps.common.counts import starts_text
from apps.common.number_text import group_thousands
from apps.exchange.config import FxConfigurationError
from apps.exchange.domain import FxDomainError
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion
from apps.exchange.web.gateways import build_latest_quote_gateway
from apps.travel.models import (
    SavedScenario,
    SavedScenarioObservation,
    SavedScenarioObservationKind,
    ScenarioNotificationCadence,
    ScenarioNotificationDelivery,
    ScenarioNotificationDeliveryChannel,
    ScenarioNotificationPreference,
    ScenarioNotificationType,
)

logger = logging.getLogger("cultural_currency.travel")


@dataclass(frozen=True, slots=True)
class RateAlertProbe:
    rate: Decimal
    output_amount: Decimal
    effective_date: date
    stale: bool


@dataclass(frozen=True, slots=True)
class NotificationCandidate:
    preference_id: int
    dedupe_key: str
    title: str
    body: str
    due_at: datetime


RateProbe = Callable[[SavedScenario, datetime], RateAlertProbe]


def probe_current_scenario_rate(scenario: SavedScenario, now: datetime) -> RateAlertProbe:
    result = quote_conversion(
        amount=scenario.source_amount,
        base_currency=scenario.source_currency.code,
        quote_currency=scenario.destination_currency.code,
        quote_minor_units=scenario.destination_currency.minor_units,
        gateway=build_latest_quote_gateway(),
        now=now,
    )
    return RateAlertProbe(
        rate=result.quote.rate,
        output_amount=result.output_amount,
        effective_date=result.quote.effective_date,
        stale=result.stale,
    )


def _local_date(preference: ScenarioNotificationPreference, value: datetime) -> date | None:
    try:
        zone = ZoneInfo(preference.timezone)
    except ZoneInfoNotFoundError:
        logger.warning(
            "scenario_notification_timezone_invalid",
            extra={"preference_id": preference.pk},
        )
        return None
    return timezone.localtime(value, zone).date()


def _cadence_allows(
    preference: ScenarioNotificationPreference,
    *,
    local_today: date,
) -> bool:
    last = preference.last_delivered_at
    if last is None:
        return True
    if preference.cadence == ScenarioNotificationCadence.ONCE:
        return False

    last_local = _local_date(preference, last)
    if last_local is None:
        return False
    if preference.cadence == ScenarioNotificationCadence.DAILY:
        return last_local < local_today
    if preference.cadence == ScenarioNotificationCadence.WEEKLY:
        return (local_today - last_local).days >= 7
    return False


def _period_token(
    preference: ScenarioNotificationPreference,
    *,
    local_today: date,
) -> str:
    if preference.cadence == ScenarioNotificationCadence.ONCE:
        return "once"
    if preference.cadence == ScenarioNotificationCadence.DAILY:
        return local_today.isoformat()
    iso = local_today.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _format_amount(value: Decimal, minor_units: int) -> str:
    quantum = Decimal(1).scaleb(-minor_units)
    with localcontext() as context:
        context.prec = max(64, len(value.as_tuple().digits) + minor_units + 8)
        rounded = value.quantize(quantum, rounding=ROUND_HALF_EVEN)
    return format(rounded, f".{minor_units}f") if minor_units else format(rounded, "f")


def _sum_text(value: Decimal, scenario: SavedScenario) -> str:
    currency = scenario.destination_currency
    return f"{group_thousands(_format_amount(value, currency.minor_units))} {currency.code}"


def _initial_observation(
    scenario: SavedScenario,
) -> SavedScenarioObservation | None:
    return next(
        (
            observation
            for observation in scenario.observations.all()
            if observation.kind == SavedScenarioObservationKind.INITIAL
        ),
        None,
    )


def _latest_observation(
    scenario: SavedScenario,
) -> SavedScenarioObservation | None:
    observations = tuple(scenario.observations.all())
    if not observations:
        return None
    return max(observations, key=lambda item: (item.recorded_at, item.pk))


def _pre_trip_candidate(
    preference: ScenarioNotificationPreference,
    *,
    now: datetime,
    local_today: date,
) -> NotificationCandidate | None:
    scenario = preference.scenario
    start = scenario.travel_start_date
    if start is None:
        return None

    days = (start - local_today).days
    if days < 0 or days > 7:
        return None

    return NotificationCandidate(
        preference_id=preference.pk,
        dedupe_key=f"pre-trip:{start.isoformat()}:{_period_token(preference, local_today=local_today)}",
        title=_("%(trip)s. %(start)s")
        % {"trip": scenario.title or _("Saved trip"), "start": starts_text(days)},
        body=_(
            "See on one page what changed since you saved it, which holidays fall into your "
            "stay and how people pay there."
        ),
        due_at=now,
    )


def _freshness_candidate(
    preference: ScenarioNotificationPreference,
    *,
    now: datetime,
    local_today: date,
) -> NotificationCandidate | None:
    scenario = preference.scenario
    start = scenario.travel_start_date
    if start is None:
        return None

    days_until = (start - local_today).days
    if days_until < 0 or days_until > 14:
        return None

    observation = _latest_observation(scenario)
    if observation is None:
        return None

    age_days = max(0, (now - observation.fetched_at).days)
    if not observation.stale and age_days < 7:
        return None

    return NotificationCandidate(
        preference_id=preference.pk,
        dedupe_key=(
            f"context-freshness:{observation.pk}:"
            f"{_period_token(preference, local_today=local_today)}"
        ),
        title=_("Check the rate: %(trip)s") % {"trip": scenario.title or _("Saved trip")},
        body=" ".join(
            (
                _("The rate you keep is not the newest one.")
                if observation.stale
                else ngettext(
                    "The newest rate you keep is %(count)s day old.",
                    "The newest rate you keep is %(count)s days old.",
                    age_days,
                )
                % {"count": age_days},
                _("Check it before you go, and save the offline copy again if you use one."),
            )
        ),
        due_at=now,
    )


def _rate_alert_candidate(
    preference: ScenarioNotificationPreference,
    *,
    now: datetime,
    local_today: date,
    rate_probe: RateProbe,
) -> NotificationCandidate | None:
    scenario = preference.scenario
    threshold = preference.rate_change_threshold_percent
    initial = _initial_observation(scenario)
    if threshold is None or initial is None or initial.rate <= 0:
        return None

    try:
        probe = rate_probe(scenario, now)
    except (FxConfigurationError, FxDomainError, FxProviderError, ValueError) as exc:
        logger.warning(
            "scenario_notification_rate_probe_unavailable",
            extra={
                "preference_id": preference.pk,
                "scenario_id": scenario.pk,
                "error_code": exc.__class__.__name__,
            },
        )
        return None

    if probe.stale or probe.rate <= 0:
        return None

    try:
        percent = ((probe.rate - initial.rate) / initial.rate * Decimal("100")).quantize(
            Decimal("0.1"),
            rounding=ROUND_HALF_EVEN,
        )
    except InvalidOperation:
        return None
    if abs(percent) < threshold:
        return None

    difference = probe.output_amount - initial.output_amount
    if difference > 0:
        comparison = _("%(sum)s more than when you saved it")
    elif difference < 0:
        comparison = _("%(sum)s less than when you saved it")
    else:
        comparison = _("the same rounded sum as when you saved it")
    if difference:
        comparison %= {"sum": _sum_text(abs(difference), scenario)}

    return NotificationCandidate(
        preference_id=preference.pk,
        dedupe_key=(
            f"rate-alert:{probe.effective_date.isoformat()}:{probe.rate}:"
            f"{_period_token(preference, local_today=local_today)}"
        ),
        title=_("%(trip)s: the rate moved by %(percent)s%%")
        % {
            "trip": scenario.title or _("Saved trip"),
            "percent": group_thousands(str(abs(percent))),
        },
        body=_(
            "The sum you saved is now worth %(sum)s, %(comparison)s. "
            "This is information, not advice to exchange money."
        )
        % {"sum": _sum_text(probe.output_amount, scenario), "comparison": comparison},
        due_at=now,
    )


def _candidate(
    preference: ScenarioNotificationPreference,
    *,
    now: datetime,
    local_today: date,
    rate_probe: RateProbe,
) -> NotificationCandidate | None:
    match preference.notification_type:
        case ScenarioNotificationType.PRE_TRIP:
            return _pre_trip_candidate(preference, now=now, local_today=local_today)
        case ScenarioNotificationType.CONTEXT_FRESHNESS:
            return _freshness_candidate(preference, now=now, local_today=local_today)
        case ScenarioNotificationType.RATE_ALERT:
            return _rate_alert_candidate(
                preference, now=now, local_today=local_today, rate_probe=rate_probe
            )
    return None


def collect_due_notification_candidates(
    *,
    now: datetime | None = None,
    scenario_ids: Iterable[int] | None = None,
    rate_probe: RateProbe | None = None,
) -> tuple[NotificationCandidate, ...]:
    selected_now = now or timezone.now()
    probe = rate_probe or probe_current_scenario_rate

    preferences = (
        ScenarioNotificationPreference.objects.filter(
            enabled=True,
            delivery_channel=ScenarioNotificationDeliveryChannel.IN_APP,
        )
        .select_related(
            "scenario",
            "scenario__user",
            "scenario__source_currency",
            "scenario__destination_currency",
        )
        .prefetch_related("scenario__observations")
        .order_by("id")
    )
    if scenario_ids is not None:
        ids = tuple({int(value) for value in scenario_ids})
        if not ids:
            return ()
        preferences = preferences.filter(scenario_id__in=ids)

    candidates: list[NotificationCandidate] = []
    for preference in preferences:
        local_today = _local_date(preference, selected_now)
        if local_today is None or not _cadence_allows(preference, local_today=local_today):
            continue

        with override(preference.language):
            candidate = _candidate(
                preference, now=selected_now, local_today=local_today, rate_probe=probe
            )

        if candidate is not None:
            candidates.append(candidate)

    return tuple(candidates)


def generate_due_notifications(
    *,
    now: datetime | None = None,
    scenario_ids: Iterable[int] | None = None,
    rate_probe: RateProbe | None = None,
) -> tuple[ScenarioNotificationDelivery, ...]:
    selected_now = now or timezone.now()
    candidates = collect_due_notification_candidates(
        now=selected_now,
        scenario_ids=scenario_ids,
        rate_probe=rate_probe,
    )
    created: list[ScenarioNotificationDelivery] = []

    for candidate in candidates:
        with transaction.atomic():
            preference = (
                ScenarioNotificationPreference.objects.select_for_update()
                .select_related("scenario")
                .get(pk=candidate.preference_id)
            )
            if not preference.enabled:
                continue
            local_today = _local_date(preference, selected_now)
            if local_today is None or not _cadence_allows(preference, local_today=local_today):
                continue

            delivery, was_created = ScenarioNotificationDelivery.objects.get_or_create(
                preference=preference,
                dedupe_key=candidate.dedupe_key,
                defaults={
                    "title": candidate.title,
                    "body": candidate.body,
                },
            )
            if not was_created:
                continue

            ScenarioNotificationPreference.objects.filter(pk=preference.pk).update(
                last_delivered_at=selected_now,
            )
            created.append(delivery)

    return tuple(created)


def notifications_for_user(user, *, limit: int = 50):
    if not user.is_authenticated:
        return ScenarioNotificationDelivery.objects.none()
    return (
        ScenarioNotificationDelivery.objects.filter(
            preference__scenario__user=user,
        )
        .select_related(
            "preference",
            "preference__scenario__destination_country",
            "preference__scenario__destination_city",
        )
        .order_by("-created_at", "-id")[:limit]
    )


def mark_notification_read(user, *, delivery_id: int) -> bool:
    if not user.is_authenticated:
        return False
    updated = ScenarioNotificationDelivery.objects.filter(
        pk=delivery_id,
        preference__scenario__user=user,
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    return bool(updated)


def mark_all_notifications_read(user) -> int:
    if not user.is_authenticated:
        return 0
    return ScenarioNotificationDelivery.objects.filter(
        preference__scenario__user=user,
        read_at__isnull=True,
    ).update(read_at=timezone.now())
