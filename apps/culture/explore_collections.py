from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.country_text import country_in_sentence, local_name
from apps.common.counts import join_words
from apps.countries.models import CountryCurrency
from apps.countries.travel_notice import may_be_suggested
from apps.culture.city_profile import build_city_money_profile
from apps.culture.currency_stories import PART_CATEGORIES, StoryPart
from apps.culture.explore import (
    EXPLORE_DESTINATION_LIMIT,
    ExploreDestination,
    build_explore_destinations,
)
from apps.culture.models import CulturalProfile, StoryMoment
from apps.culture.price_quality import MAX_PRICE_KINDS
from apps.culture.provenance import is_valid_provenance_url
from apps.culture.services import build_destination_context


class ExploreCollectionKind(StrEnum):
    CITY_MONEY_PROFILES = "city_money_profiles"
    CURRENCY_STORIES = "currency_stories"
    CASH_CARD_BEHAVIOUR = "cash_card_behaviour"
    SHARED_CURRENCY_COUNTRIES = "shared_currency_countries"
    RECENTLY_REVIEWED_DESTINATIONS = "recently_reviewed_destinations"


@dataclass(frozen=True, slots=True)
class ExploreCollectionEvidence:
    source_name: str
    source_url: str
    evidence_date: date | None = None


@dataclass(frozen=True, slots=True)
class ExploreCollectionItem:
    """One neutral discovery item backed by explicit reviewed evidence."""

    key: str
    title: str
    summary: str
    country_codes: tuple[str, ...]
    currency_codes: tuple[str, ...]
    evidence: tuple[ExploreCollectionEvidence, ...]
    reviewed_on: date | None = None
    city_slug: str = ""

    @property
    def has_provenance(self) -> bool:
        return bool(self.evidence) and all(
            is_valid_provenance_url(item.source_url) for item in self.evidence
        )


@dataclass(frozen=True, slots=True)
class ExploreCollection:
    kind: ExploreCollectionKind
    slug: str
    title: str
    description: str
    items: tuple[ExploreCollectionItem, ...]


_COLLECTION_ORDER: tuple[ExploreCollectionKind, ...] = (
    ExploreCollectionKind.CITY_MONEY_PROFILES,
    ExploreCollectionKind.CURRENCY_STORIES,
    ExploreCollectionKind.CASH_CARD_BEHAVIOUR,
    ExploreCollectionKind.SHARED_CURRENCY_COUNTRIES,
    ExploreCollectionKind.RECENTLY_REVIEWED_DESTINATIONS,
)


def _spoken_list(names: tuple[str, ...]) -> str:
    return join_words([country_in_sentence(name) for name in names])


def _dedupe_evidence(
    values: tuple[ExploreCollectionEvidence, ...],
) -> tuple[ExploreCollectionEvidence, ...]:
    seen: set[str] = set()
    result: list[ExploreCollectionEvidence] = []
    for value in values:
        if value.source_url in seen or not is_valid_provenance_url(value.source_url):
            continue
        seen.add(value.source_url)
        result.append(value)
    return tuple(result)


def _daily_share(
    items: list[ExploreCollectionItem], *, limit: int, day: date
) -> tuple[ExploreCollectionItem, ...]:
    """Give every place its turn: an A to Z list cut short would always show the same few."""

    if len(items) <= limit:
        return tuple(items)
    start = day.toordinal() * limit % len(items)
    chosen = {(start + offset) % len(items) for offset in range(limit)}
    return tuple(items[index] for index in sorted(chosen))


def _city_profile_items(
    *,
    destinations: tuple[ExploreDestination, ...],
    as_of: date,
    limit: int,
) -> tuple[ExploreCollectionItem, ...]:
    items: list[ExploreCollectionItem] = []
    for destination in destinations:
        if not destination.is_city_scope or not may_be_suggested(destination.country_code):
            continue
        profile = build_city_money_profile(
            country_code=destination.country_code,
            city_slug=destination.city_slug,
            as_of=as_of,
        )
        if profile is None:
            continue
        direct_prices = tuple(
            price for price in profile.prices if price.city_slug == profile.city_slug
        )
        evidence = _dedupe_evidence(
            tuple(
                ExploreCollectionEvidence(
                    source_name=price.source_name,
                    source_url=price.source_url,
                    evidence_date=price.observed_at,
                )
                for price in direct_prices
            )
        )
        if not evidence:
            continue
        reviewed_on = max(item.evidence_date for item in evidence if item.evidence_date is not None)
        items.append(
            ExploreCollectionItem(
                key=f"city:{profile.country_code}:{profile.city_slug}",
                title=profile.scope_label,
                summary=(
                    _(
                        "%(direct_price_count)s everyday price%(else)s checked in this city, in "
                        "%(currency_code)s."
                    )
                    % {
                        "direct_price_count": profile.direct_price_count,
                        "else": "s" if profile.direct_price_count != 1 else "",
                        "currency_code": profile.currency_code,
                    }
                ),
                country_codes=(profile.country_code,),
                currency_codes=(profile.currency_code,),
                city_slug=profile.city_slug,
                reviewed_on=reviewed_on,
                evidence=evidence,
            )
        )
    items.sort(key=lambda item: (item.title.casefold(), item.key))
    return _daily_share(items, limit=limit, day=as_of)


def _story_items(*, as_of: date, limit: int) -> tuple[ExploreCollectionItem, ...]:
    """The surprising fact of each currency. A few a day, so there is something new to read."""

    places: dict[int, list[str]] = {}
    for link in CountryCurrency.objects.current(as_of).primary().select_related("country"):
        places.setdefault(link.currency_id, []).append(link.country.iso2)
    queryset = (
        StoryMoment.objects.published()
        .filter(
            category=PART_CATEGORIES[StoryPart.SURPRISE],
            currencies__isnull=False,
            verified_at__isnull=False,
        )
        .distinct()
        .prefetch_related("currencies")
        .order_by("title", "pk")
    )
    items: list[ExploreCollectionItem] = []
    for moment in queryset:
        evidence = tuple(
            ExploreCollectionEvidence(
                source_name=name,
                source_url=url,
                evidence_date=moment.source_published_at or moment.verified_at.date(),
            )
            for name, url in (
                (moment.source_name, moment.source_url),
                (moment.second_source_name, moment.second_source_url),
            )
            if name and is_valid_provenance_url(url)
        )
        if not evidence:
            continue
        currencies = tuple(moment.currencies.all())
        items.append(
            ExploreCollectionItem(
                key=f"story:{moment.pk}",
                title=moment.title,
                summary=moment.summary,
                country_codes=tuple(
                    sorted({iso2 for row in currencies for iso2 in places.get(row.pk, ())})
                ),
                currency_codes=tuple(sorted(row.code for row in currencies)),
                reviewed_on=moment.verified_at.date(),
                evidence=evidence,
            )
        )
    return _daily_share(items, limit=limit, day=as_of)


def _payment_items(*, as_of: date, limit: int) -> tuple[ExploreCollectionItem, ...]:
    links = {
        link.country_id: link
        for link in (
            CountryCurrency.objects.current(as_of).primary().select_related("country", "currency")
        )
    }
    profiles = (
        CulturalProfile.objects.filter(
            country_id__in=links,
            country__is_active=True,
            is_published=True,
            verified_at__isnull=False,
        )
        .exclude(source_name="")
        .exclude(source_url="")
        .select_related("country")
        .order_by("country__name", "country__iso2")
    )
    items: list[ExploreCollectionItem] = []
    for profile in profiles:
        if not is_valid_provenance_url(profile.source_url):
            continue
        if not may_be_suggested(profile.country.iso2):
            continue
        if not any(
            value.strip()
            for value in (
                profile.payment_customs,
                profile.cash_usage,
                profile.atm_notes,
                profile.tipping,
                profile.dcc_warning,
            )
        ):
            continue
        link = links[profile.country_id]
        items.append(
            ExploreCollectionItem(
                key=f"payment:{profile.country.iso2}",
                title=profile.country.name,
                summary=profile.summary.strip() or _("How to pay by card and cash."),
                country_codes=(profile.country.iso2,),
                currency_codes=(link.currency.code,),
                reviewed_on=profile.verified_at.date(),
                evidence=(
                    ExploreCollectionEvidence(
                        source_name=profile.source_name,
                        source_url=profile.source_url,
                        evidence_date=profile.verified_at.date(),
                    ),
                ),
            )
        )
    return _daily_share(items, limit=limit, day=as_of)


def _shared_currency_items(*, as_of: date, limit: int) -> tuple[ExploreCollectionItem, ...]:
    links = tuple(
        CountryCurrency.objects.current(as_of)
        .primary()
        .select_related("country", "currency")
        .order_by("currency__code", "country__name", "country__iso2")
    )
    grouped: dict[int, list[CountryCurrency]] = {}
    for link in links:
        if not is_valid_provenance_url(link.source):
            continue
        grouped.setdefault(link.currency_id, []).append(link)

    items: list[ExploreCollectionItem] = []
    for currency_id in sorted(
        grouped,
        key=lambda key: (grouped[key][0].currency.code, key),
    ):
        group = grouped[currency_id]
        if len(group) < 2:
            continue
        currency = group[0].currency
        countries = tuple(link.country.iso2 for link in group)
        country_names = tuple(link.country.name for link in group)
        evidence = _dedupe_evidence(
            tuple(
                ExploreCollectionEvidence(
                    source_name=_("%(name)s currency") % {"name": local_name(link.country.name)},
                    source_url=link.source,
                )
                for link in group
            )
        )
        if not evidence:
            continue
        items.append(
            ExploreCollectionItem(
                key=f"shared-currency:{currency.code}",
                title=f"{currency.name} · {currency.code}",
                summary=_("You pay with it in %(spoken_list)s.")
                % {"spoken_list": _spoken_list(country_names)},
                country_codes=countries,
                currency_codes=(currency.code,),
                evidence=evidence,
            )
        )
        if len(items) >= limit:
            break
    return tuple(items)


def _destination_evidence(
    destination: ExploreDestination,
    *,
    as_of: date,
) -> tuple[ExploreCollectionEvidence, ...]:
    context = build_destination_context(
        country_code=destination.country_code,
        city_slug=destination.city_slug,
        converted_amount=Decimal("1"),
        quote_currency=destination.currency_code,
        as_of=as_of,
        price_limit=MAX_PRICE_KINDS,
    )
    if context is None:
        return ()

    values: list[ExploreCollectionEvidence] = []
    for price in context.prices:
        if destination.is_city_scope and price.city_slug not in {"", destination.city_slug}:
            continue
        if not destination.is_city_scope and price.city_slug:
            continue
        values.append(
            ExploreCollectionEvidence(
                source_name=price.source_name,
                source_url=price.source_url,
                evidence_date=price.observed_at,
            )
        )
    if context.payment is not None:
        values.append(
            ExploreCollectionEvidence(
                source_name=context.payment.source_name,
                source_url=context.payment.source_url,
                evidence_date=context.payment.verified_at.date(),
            )
        )
    return _dedupe_evidence(tuple(values))


def _recent_destination_items(
    *,
    destinations: tuple[ExploreDestination, ...],
    as_of: date,
    limit: int,
) -> tuple[ExploreCollectionItem, ...]:
    items: list[ExploreCollectionItem] = []
    for destination in destinations:
        if not may_be_suggested(destination.country_code):
            continue
        evidence = _destination_evidence(destination, as_of=as_of)
        if not evidence:
            continue
        reviewed_on = destination.latest_price_observed_at or destination.payment_verified_at
        if reviewed_on is None:
            continue
        items.append(
            ExploreCollectionItem(
                key=(
                    f"destination:{destination.country_code}:{destination.city_slug}"
                    if destination.city_slug
                    else f"destination:{destination.country_code}"
                ),
                title=destination.scope_label,
                summary=(
                    _("Everyday prices and how to pay in this city.")
                    if destination.is_city_scope
                    else _("How to pay in this country.")
                ),
                country_codes=(destination.country_code,),
                currency_codes=(destination.currency_code,),
                city_slug=destination.city_slug,
                reviewed_on=reviewed_on,
                evidence=evidence,
            )
        )

    items.sort(
        key=lambda item: (
            -(item.reviewed_on.toordinal() if item.reviewed_on is not None else 0),
            item.title.casefold(),
            item.key,
        )
    )
    return tuple(items[:limit])


def build_explore_collections(
    *,
    as_of: date | None = None,
    item_limit: int = 6,
    destinations: tuple[ExploreDestination, ...] | None = None,
) -> tuple[ExploreCollection, ...]:
    """Compose neutral Explore collections only from reviewed canonical evidence."""

    if not 1 <= item_limit <= 12:
        raise ValueError("Explore collection item limit must be between 1 and 12.")

    selected_date = as_of or timezone.localdate()
    destination_rows = (
        destinations
        if destinations is not None
        else build_explore_destinations(as_of=selected_date, limit=EXPLORE_DESTINATION_LIMIT)
    )

    items_by_kind: dict[ExploreCollectionKind, tuple[ExploreCollectionItem, ...]] = {
        ExploreCollectionKind.CITY_MONEY_PROFILES: _city_profile_items(
            destinations=destination_rows,
            as_of=selected_date,
            limit=item_limit,
        ),
        ExploreCollectionKind.CURRENCY_STORIES: _story_items(
            as_of=selected_date,
            limit=item_limit,
        ),
        ExploreCollectionKind.CASH_CARD_BEHAVIOUR: _payment_items(
            as_of=selected_date,
            limit=item_limit,
        ),
        ExploreCollectionKind.SHARED_CURRENCY_COUNTRIES: _shared_currency_items(
            as_of=selected_date,
            limit=item_limit,
        ),
        ExploreCollectionKind.RECENTLY_REVIEWED_DESTINATIONS: _recent_destination_items(
            destinations=destination_rows,
            as_of=selected_date,
            limit=item_limit,
        ),
    }
    metadata = {
        ExploreCollectionKind.CITY_MONEY_PROFILES: (
            "city-money-profiles",
            _("City money guides"),
            _("Cities with their own checked prices."),
        ),
        ExploreCollectionKind.CURRENCY_STORIES: (
            "currency-stories",
            _("Currency stories"),
            _("Things worth retelling about the money you meet. New ones every day."),
        ),
        ExploreCollectionKind.CASH_CARD_BEHAVIOUR: (
            "cash-card-behaviour",
            _("Cash and card behaviour"),
            _("Where cards work and when to carry cash."),
        ),
        ExploreCollectionKind.SHARED_CURRENCY_COUNTRIES: (
            "shared-currency-countries",
            _("Countries sharing a currency"),
            _("One currency, several countries."),
        ),
        ExploreCollectionKind.RECENTLY_REVIEWED_DESTINATIONS: (
            "recently-reviewed-destinations",
            _("Latest checks"),
            _("Newest checks first, never by popularity or price."),
        ),
    }

    collections: list[ExploreCollection] = []
    for kind in _COLLECTION_ORDER:
        items = items_by_kind[kind]
        if not items:
            continue
        slug, title, description = metadata[kind]
        collections.append(
            ExploreCollection(
                kind=kind,
                slug=slug,
                title=title,
                description=description,
                items=items,
            )
        )
    return tuple(collections)
