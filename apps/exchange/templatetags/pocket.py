from __future__ import annotations

from django import template
from django.db import DatabaseError
from django.urls import reverse

from apps.accounts.preferences import home_currency_code
from apps.countries.main_city import main_city_slug
from apps.countries.models import City

register = template.Library()


def _only_city(country_code: str) -> str:
    found = City.objects.filter(country__iso2=country_code.upper(), is_active=True)
    return found.order_by("name").values_list("slug", flat=True).first() or ""


@register.inclusion_tag("components/exchange/pocket_copy.html", takes_context=True)
def pocket_copy(
    context: template.Context, country_code: str, city_slug: str = "", home_code: str = ""
) -> dict[str, str]:
    """Ask the browser to keep the pocket guide of a place. Without scripts it draws nothing."""

    try:
        slug = city_slug or main_city_slug(country_code) or _only_city(country_code)
    except DatabaseError:
        slug = ""
    if not country_code or not slug:
        return {"url": "", "home_code": ""}
    request = context.get("request")
    if not home_code and request is not None:
        try:
            home_code = home_currency_code(request.user)
        except DatabaseError:
            home_code = ""
    return {
        "url": reverse(
            "pocket_guide", kwargs={"country_code": country_code.upper(), "city_slug": slug}
        ),
        "home_code": home_code,
    }
