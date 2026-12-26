"""The list of public pages for search engines. It holds only pages that open right now."""

from __future__ import annotations

from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.utils import timezone

from apps.common.language import address_in, page_language
from apps.common.public_pages import OPEN_PAGES
from apps.countries.models import Country
from apps.culture.country_profile import build_country_money_profile
from apps.culture.currency_stories import SPOKEN_NAMES, currency_stories, story_url
from apps.culture.pictures import all_pictures
from apps.exchange.city_prices import priced_cities
from apps.exchange.pair_page import paired_currencies, year_average
from apps.exchange.pair_page_presentation import pair_url


class PageSitemap(Sitemap):
    """Every section lists ready addresses, so nothing has to be looked up twice.

    Each page appears once per language, beside links to its other languages.
    """

    i18n = True
    alternates = True
    x_default = True

    def location(self, item: str) -> str:
        return address_in(item, page_language())


class OpenPages(PageSitemap):
    def items(self) -> list[str]:
        return [reverse(name) for name in OPEN_PAGES]


class Guides(PageSitemap):
    def items(self) -> list[str]:
        codes = (
            Country.objects.filter(is_active=True).order_by("iso2").values_list("iso2", flat=True)
        )
        countries = [
            reverse("country_money_profile", kwargs={"country_code": code})
            for code in codes
            if build_country_money_profile(country_code=code) is not None
        ]
        cities = [
            reverse(
                "city_money_profile",
                kwargs={"country_code": city.city.country.iso2, "city_slug": city.city.slug},
            )
            for city in priced_cities(as_of=timezone.localdate()).values()
        ]
        return countries + cities


class CurrencyStoryPages(PageSitemap):
    def items(self) -> list[str]:
        found = currency_stories(SPOKEN_NAMES)
        return [story_url(code) for code, item in found.items() if item.stories]


class Pictures(PageSitemap):
    def items(self) -> list[str]:
        return [picture.url for picture in all_pictures()]


class CurrencyPairs(PageSitemap):
    """Only pairs that can always answer with a number, even before anyone converts them."""

    def items(self) -> list[str]:
        today = timezone.localdate()
        codes = tuple(paired_currencies(priced_cities(as_of=today)))
        return [
            pair_url(base, quote)
            for base in codes
            for quote in codes
            if base != quote and year_average(base, quote, today=today) is not None
        ]


SITEMAPS: dict[str, type[Sitemap]] = {
    "pages": OpenPages,
    "guides": Guides,
    "currencies": CurrencyStoryPages,
    "pictures": Pictures,
    "pairs": CurrencyPairs,
}
