from __future__ import annotations

from django import template
from django.utils.html import format_html
from django.utils.translation import gettext as _

from apps.common.data_text import local_text
from apps.countries.travel_notice import travel_notice_for

register = template.Library()


@register.inclusion_tag("components/country/travel_notice.html")
def travel_notice(country_code: str) -> dict[str, object]:
    """Warn before anything else. A country without a warning draws nothing."""

    return {"notice": travel_notice_for(str(country_code or ""))}


@register.simple_tag
def travel_notice_line(country_code: str) -> str:
    """One line for a list of countries. The page of the country says the rest."""

    notice = travel_notice_for(str(country_code or ""))
    if notice is None:
        return ""
    return format_html(
        '<p class="qa-saved-row__meta"><strong>{}</strong> {}</p>',
        local_text(notice.title),
        _("Read the travel advice first."),
    )
