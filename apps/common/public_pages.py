"""Which pages search engines may list, their one address each, and `robots.txt`."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from django.http import HttpRequest, HttpResponse
from django.urls import reverse
from django.views.decorators.http import require_GET

# Pages that answer without any input.
OPEN_PAGES = (
    "converter",
    "explore",
    "destination_mode",
    "destination_comparison",
    "same_amount_destinations",
    "ask",
    "is_it_enough",
    "price_check",
    "prices",
    "where_further",
    "where_dearer",
    "where_working_time",
    "where_cash",
    "usual_day",
    "money_feel",
    "wallet",
    "money_atlas",
    "five_days",
    "bill",
    "shopping_calculation",
    "historical_rates",
    "rates_through_time",
    "time_machine",
    "daily_riddle",
    "pictures",
    "trip_in_year",
    "family_sum",
    "life_in_money",
    "life_sheet",
    "how_it_works",
    "privacy",
)
# Pages named by their address. The functions give the one spelling we use.
NAMED_PAGES: Mapping[str, Mapping[str, Callable[[str], str]]] = {
    "country_money_profile": {"country_code": str.upper},
    "city_money_profile": {"country_code": str.upper, "city_slug": str.lower},
    "currency_story": {"currency_code": str.upper},
    "picture": {"slug": str.lower},
    "thing_prices": {"thing": str.lower},
    "country_history": {"country_code": str.upper},
    "currency_pair": {"base": str.lower, "quote": str.lower},
}


def canonical_path(request: HttpRequest) -> str:
    """The address to list, or an empty string for a page that should not name one.

    A shared answer lives in the query of an open page. Naming the bare page there would make some
    messengers preview that page instead, so such an address stays without a canonical link.
    """

    match = request.resolver_match
    if match is None:
        return ""
    if match.url_name in NAMED_PAGES:
        spelling = NAMED_PAGES[match.url_name]
        return reverse(
            match.url_name,
            kwargs={name: spelling[name](text) for name, text in match.kwargs.items()},
        )
    if match.url_name in OPEN_PAGES and not request.GET:
        return reverse(match.url_name)
    return ""


# These read a page only to show a link that a person has already sent.
_LINK_PREVIEWS = (
    "Twitterbot",
    "facebookexternalhit",
    "LinkedInBot",
    "Slackbot-LinkExpanding",
    "Discordbot",
    "TelegramBot",
    "WhatsApp",
)
_PRIVATE_PATHS = ("/accounts/", "/uk/accounts/", "/admin/", "/api/")


@require_GET
def robots_txt(request: HttpRequest) -> HttpResponse:
    """Keep crawlers off every address with a query: there a visit can ask for a new rate."""

    private = [f"Disallow: {path}" for path in _PRIVATE_PATHS]
    lines = [
        *(f"User-agent: {name}" for name in _LINK_PREVIEWS),
        *private,
        "",
        "User-agent: *",
        *private,
        "Disallow: /*?",
        "",
        f"Sitemap: {request.build_absolute_uri(reverse('sitemap'))}",
        "",
    ]
    response = HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, max-age=3600"
    return response
