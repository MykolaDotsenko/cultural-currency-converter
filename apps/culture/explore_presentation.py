from __future__ import annotations

from datetime import date
from urllib.parse import urlencode

from django.urls import reverse

from apps.common.presentation.media_view_models import ImageViewModel
from apps.countries.scene_presentation import country_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.culture.explore import ExploreDestination
from apps.culture.explore_collections import (
    ExploreCollection,
    ExploreCollectionItem,
    ExploreCollectionKind,
)
from apps.culture.explore_navigation import ExploreRegionNode


def _destination_token(*, country_code: str, city_slug: str = "") -> str:
    code = country_code.upper().strip()
    slug = city_slug.strip().lower()
    return f"{code}:{slug}" if slug else code


def _converter_url(*, country_code: str, currency_code: str, city_slug: str = "") -> str:
    params = {
        "load": "1",
        "destination_country": country_code,
        "destination_currency": currency_code,
    }
    if city_slug:
        params["destination_city_slug"] = city_slug
    return f"{reverse('converter')}?{urlencode(params)}"


def _country_profile_url(*, country_code: str) -> str:
    return reverse("country_money_profile", kwargs={"country_code": country_code})


def _city_profile_url(*, country_code: str, city_slug: str) -> str:
    return reverse(
        "city_money_profile",
        kwargs={"country_code": country_code, "city_slug": city_slug},
    )


def _comparison_url(*, destination_token: str) -> str:
    params = {"left_destination": destination_token}
    return f"{reverse('destination_comparison')}?{urlencode(params)}"


def build_explore_destination_cards(
    destinations: tuple[ExploreDestination, ...],
) -> tuple[dict[str, object], ...]:
    cards: list[dict[str, object]] = []
    for destination in destinations:
        token = _destination_token(
            country_code=destination.country_code,
            city_slug=destination.city_slug,
        )
        cards.append(
            {
                "destination": destination,
                "token": token,
                "theme": country_theme_key(destination.country_code),
                "comparison_url": _comparison_url(destination_token=token),
                "converter_url": _converter_url(
                    country_code=destination.country_code,
                    currency_code=destination.currency_code,
                    city_slug=destination.city_slug,
                ),
                "profile_url": (
                    _city_profile_url(
                        country_code=destination.country_code,
                        city_slug=destination.city_slug,
                    )
                    if destination.city_slug
                    else _country_profile_url(country_code=destination.country_code)
                ),
            }
        )
    return tuple(cards)


def build_explore_region_components(
    regions: tuple[ExploreRegionNode, ...],
) -> tuple[dict[str, object], ...]:
    components: list[dict[str, object]] = []
    for region in regions:
        countries: list[dict[str, object]] = []
        for country in region.countries:
            cities = tuple(
                {
                    "token": _destination_token(
                        country_code=country.country_code,
                        city_slug=city.slug,
                    ),
                    "country_code": country.country_code,
                    "country_name": country.country_name,
                    "slug": city.slug,
                    "name": city.name,
                    "scope_label": city.scope_label,
                    "currency_code": city.currency_code,
                    "theme": country_theme_key(country.country_code),
                    "profile_url": _city_profile_url(
                        country_code=country.country_code,
                        city_slug=city.slug,
                    ),
                    "converter_url": _converter_url(
                        country_code=country.country_code,
                        currency_code=city.currency_code,
                        city_slug=city.slug,
                    ),
                    "comparison_url": _comparison_url(
                        destination_token=_destination_token(
                            country_code=country.country_code,
                            city_slug=city.slug,
                        )
                    ),
                }
                for city in country.cities
            )
            countries.append(
                {
                    "token": _destination_token(country_code=country.country_code),
                    "country_code": country.country_code,
                    "country_name": country.country_name,
                    "subregion": country.subregion,
                    "currency_code": country.currency_code,
                    "theme": country_theme_key(country.country_code),
                    "scene": country_scene_component(country.country_code),
                    "has_country_scope": country.has_country_scope,
                    "profile_url": _country_profile_url(country_code=country.country_code),
                    "converter_url": (
                        _converter_url(
                            country_code=country.country_code,
                            currency_code=country.currency_code,
                        )
                        if country.has_country_scope
                        else ""
                    ),
                    "comparison_url": (
                        _comparison_url(
                            destination_token=_destination_token(
                                country_code=country.country_code,
                            )
                        )
                        if country.has_country_scope
                        else ""
                    ),
                    "cities": cities,
                }
            )
        components.append(
            {
                "slug": region.slug,
                "name": region.name,
                "countries": tuple(countries),
            }
        )
    return tuple(components)


def _collection_action(
    *,
    kind: ExploreCollectionKind,
    item: ExploreCollectionItem,
    selected_date: date,
) -> tuple[str, str]:
    country_code = item.country_codes[0] if item.country_codes else ""
    currency_code = item.currency_codes[0] if item.currency_codes else ""

    if item.city_slug and country_code:
        return (
            _city_profile_url(country_code=country_code, city_slug=item.city_slug),
            "Open city guide",
        )

    if kind is ExploreCollectionKind.CURRENCY_STORIES and (country_code or currency_code):
        params = {
            "destination_country": country_code,
            "destination_currency": currency_code,
            "selected_date": selected_date.isoformat(),
            "historical": "0",
        }
        return f"{reverse('money_culture_story')}?{urlencode(params)}", "Read money story"

    if kind is ExploreCollectionKind.CASH_CARD_BEHAVIOUR and country_code and currency_code:
        return (
            _converter_url(country_code=country_code, currency_code=currency_code),
            "Convert with this in mind",
        )

    if kind is ExploreCollectionKind.SHARED_CURRENCY_COUNTRIES:
        return "#regional-directory", "Browse countries"

    if country_code and currency_code:
        return (
            _converter_url(country_code=country_code, currency_code=currency_code),
            "Open destination",
        )

    return "", ""


def build_explore_collection_components(
    collections: tuple[ExploreCollection, ...],
    *,
    selected_date: date,
    teaser_media_by_country: dict[str, ImageViewModel] | None = None,
) -> tuple[dict[str, object], ...]:
    components: list[dict[str, object]] = []
    teaser_media = teaser_media_by_country or {}
    for collection in collections:
        items: list[dict[str, object]] = []
        for item in collection.items:
            action_url, action_label = _collection_action(
                kind=collection.kind,
                item=item,
                selected_date=selected_date,
            )
            comparison_url = ""
            if (
                collection.kind
                in {
                    ExploreCollectionKind.CITY_MONEY_PROFILES,
                    ExploreCollectionKind.CASH_CARD_BEHAVIOUR,
                    ExploreCollectionKind.RECENTLY_REVIEWED_DESTINATIONS,
                }
                and len(item.country_codes) == 1
            ):
                comparison_url = _comparison_url(
                    destination_token=_destination_token(
                        country_code=item.country_codes[0],
                        city_slug=item.city_slug,
                    )
                )
            items.append(
                {
                    "key": item.key,
                    "title": item.title,
                    "summary": item.summary,
                    "country_codes": item.country_codes,
                    "currency_codes": item.currency_codes,
                    "reviewed_on": item.reviewed_on,
                    "city_slug": item.city_slug,
                    "evidence": item.evidence,
                    "action_url": action_url,
                    "action_label": action_label,
                    "comparison_url": comparison_url,
                    "theme": (
                        country_theme_key(item.country_codes[0])
                        if len(item.country_codes) == 1
                        else ""
                    ),
                    "teaser_image": (
                        teaser_media.get(item.country_codes[0])
                        if len(item.country_codes) == 1
                        else None
                    ),
                }
            )
        components.append(
            {
                "kind": collection.kind.value,
                "slug": collection.slug,
                "title": collection.title,
                "description": collection.description,
                "items": tuple(items),
            }
        )
    return tuple(components)
