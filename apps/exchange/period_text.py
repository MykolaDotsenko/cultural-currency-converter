"""How often a rate was published, and how a long series is grouped, in words."""

from collections.abc import Mapping
from datetime import date

from django.utils.formats import date_format
from django.utils.translation import gettext as _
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
    RateSeriesGrouping.WEEK: pgettext_lazy("grouping", "The average of a week"),
    RateSeriesGrouping.MONTH: pgettext_lazy("grouping", "The average of a month"),
}


def period_text(granularity: ObservationGranularity) -> str:
    return str(_PERIOD_TEXT[granularity])


def grouping_text(grouping: RateSeriesGrouping) -> str:
    return str(_GROUPING_TEXT[grouping])


def point_text(day: date, grouping: RateSeriesGrouping) -> str:
    """The name of one point: a day, or the week or month whose average it is."""

    if grouping is RateSeriesGrouping.MONTH:
        return date_format(day, "YEAR_MONTH_FORMAT")
    label = date_format(day, "SHORT_DATE_FORMAT")
    if grouping is RateSeriesGrouping.WEEK:
        return _("Week of %(day)s") % {"day": label}
    return label
