"""How often a rate was published, and how a long series is grouped, in words."""

from collections.abc import Mapping

from django.utils.translation import pgettext_lazy

from apps.exchange.domain import ObservationGranularity, RateSeriesGrouping

_PERIOD_TEXT = {
    ObservationGranularity.DAILY: pgettext_lazy("observation", "Daily"),
    ObservationGranularity.MONTHLY: pgettext_lazy("observation", "Monthly"),
    ObservationGranularity.QUARTERLY: pgettext_lazy("observation", "Quarterly"),
    ObservationGranularity.UNKNOWN: pgettext_lazy("observation", "Unknown"),
}
_GROUPING_TEXT: Mapping[RateSeriesGrouping, object] = {
    RateSeriesGrouping.DAILY: pgettext_lazy("grouping", "One day"),
    RateSeriesGrouping.WEEK: pgettext_lazy("grouping", "One week"),
    RateSeriesGrouping.MONTH: pgettext_lazy("grouping", "One month"),
}


def period_text(granularity: ObservationGranularity) -> str:
    return str(_PERIOD_TEXT[granularity])


def grouping_text(grouping: RateSeriesGrouping) -> str:
    return str(_GROUPING_TEXT[grouping])
