from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.common.data_text import local_text
from apps.countries.main_city import main_city_slug
from apps.countries.models import City, Country, CountryCurrency
from apps.culture.calendar import CalendarContext, build_calendar_context
from apps.culture.economic import EconomicContext, build_economic_context
from apps.culture.holiday_regions import holiday_region
from apps.culture.models import (
    CulturalProfile,
    StoryDatePrecision,
    StoryMoment,
    StoryMomentCategory,
    StoryMomentStatus,
    TypicalPrice,
)
from apps.culture.price_quality import MAX_PRICE_KINDS, PRICE_CONTEXT_MAX_AGE
from apps.culture.provenance import (
    ProvenanceUrlError,
    is_valid_provenance_url,
    validate_provenance_url,
)

_CAUSAL_RE = re.compile(
    r"\b(?:because|caused|causes|led to|leads to|resulted in|due to|as a result)\b",
    re.IGNORECASE,
)
_TEMPORAL_CATEGORIES = frozenset(
    {
        StoryMomentCategory.CURRENCY_INTRODUCTION,
        StoryMomentCategory.CURRENCY_RETIREMENT,
        StoryMomentCategory.REDENOMINATION,
        StoryMomentCategory.MONETARY_UNION,
        StoryMomentCategory.CASH_CHANGEOVER,
    }
)
_CURRENCY_STORY_CATEGORIES = (
    StoryMomentCategory.NAME_ORIGIN,
    StoryMomentCategory.CURRENCY_INTRODUCTION,
    StoryMomentCategory.CULTURAL_MONEY_FACT,
)


class StoryPublicationError(ValueError):
    pass


def _validate_https_url(value: str) -> None:
    try:
        validate_provenance_url(value)
    except ProvenanceUrlError as exc:
        raise StoryPublicationError(
            "Story source URL must be an absolute credential-free HTTPS URL."
        ) from exc


def _validate_publishable(moment: StoryMoment) -> None:
    if not moment.title.strip() or not moment.summary.strip():
        raise StoryPublicationError("Story moments require title and summary.")
    if not moment.source_name.strip() or not moment.source_url.strip():
        raise StoryPublicationError("Story moments require source name and URL.")
    _validate_https_url(moment.source_url)
    if bool(moment.second_source_name.strip()) != bool(moment.second_source_url.strip()):
        raise StoryPublicationError("A second story source needs both a name and a URL.")
    if moment.second_source_url:
        _validate_https_url(moment.second_source_url)
    if moment.verified_at is None:
        raise StoryPublicationError("Story moments require explicit editorial verification.")
    if not moment.countries.exists() and not moment.currencies.exists():
        raise StoryPublicationError(
            "Story moments require at least one country or currency relationship."
        )
    if moment.category in _TEMPORAL_CATEGORIES and moment.start_date is None:
        raise StoryPublicationError("Temporal story moments require start_date.")
    if (
        moment.category in _TEMPORAL_CATEGORIES
        and moment.date_precision == StoryDatePrecision.UNKNOWN
    ):
        raise StoryPublicationError("Temporal story moments require date precision.")
    if _CAUSAL_RE.search(moment.summary) and (
        not moment.supports_causality or not moment.causal_support_note.strip()
    ):
        raise StoryPublicationError(
            "Causal story wording requires explicit source support and an editorial note."
        )
    try:
        moment.full_clean()
    except ValidationError as exc:
        raise StoryPublicationError(str(exc)) from exc


def approve_story_moment(
    moment: StoryMoment,
    *,
    reviewed_at: datetime | None = None,
) -> StoryMoment:
    if moment.status in {
        StoryMomentStatus.PUBLISHED,
        StoryMomentStatus.RETIRED,
        StoryMomentStatus.REJECTED,
    }:
        raise StoryPublicationError(f"Cannot approve story in {moment.status} state.")
    previous_reviewed_at = moment.reviewed_at
    moment.reviewed_at = reviewed_at or timezone.now()
    try:
        _validate_publishable(moment)
    except Exception:
        moment.reviewed_at = previous_reviewed_at
        raise
    moment.status = StoryMomentStatus.APPROVED
    moment.save(update_fields=("status", "reviewed_at", "updated_at"))
    return moment


def publish_story_moment(
    moment: StoryMoment,
    *,
    published_at: datetime | None = None,
) -> StoryMoment:
    if moment.status != StoryMomentStatus.APPROVED:
        raise StoryPublicationError("Only approved story moments can be published.")
    _validate_publishable(moment)
    moment.status = StoryMomentStatus.PUBLISHED
    moment.published_at = published_at or timezone.now()
    moment.save(update_fields=("status", "published_at", "updated_at"))
    return moment


def retire_story_moment(moment: StoryMoment) -> StoryMoment:
    if moment.status != StoryMomentStatus.PUBLISHED:
        raise StoryPublicationError("Only published story moments can be retired.")
    moment.status = StoryMomentStatus.RETIRED
    moment.save(update_fields=("status", "updated_at"))
    return moment


def reject_story_moment(moment: StoryMoment) -> StoryMoment:
    if moment.status in {StoryMomentStatus.PUBLISHED, StoryMomentStatus.RETIRED}:
        raise StoryPublicationError("Published or retired stories cannot be rejected in place.")
    moment.status = StoryMomentStatus.REJECTED
    moment.reviewed_at = timezone.now()
    moment.save(update_fields=("status", "reviewed_at", "updated_at"))
    return moment


def select_story_moments(
    *,
    country_codes: tuple[str, ...],
    currency_codes: tuple[str, ...],
    selected_date: date,
    historical: bool,
    limit: int = 4,
) -> tuple[StoryMoment, ...]:
    if not 1 <= limit <= 8:
        raise ValueError("Story moment selection limit must be between 1 and 8.")

    filters = Q()
    if country_codes:
        filters |= Q(countries__iso2__in=country_codes)
    if currency_codes:
        by_currency = Q(currencies__code__in=currency_codes)
        # Shared money has events in many countries. Only those of the two asked about belong here.
        filters |= by_currency & Q(countries__isnull=True) if country_codes else by_currency
    if not filters:
        return ()

    queryset = (
        StoryMoment.objects.published()
        .relevant_on(selected_date, historical=historical)
        .filter(filters, verified_at__isnull=False)
        .exclude(source_name="")
        .exclude(source_url="")
        # These are told as the three stories of a currency, not as events in a timeline.
        .exclude(category__in=_CURRENCY_STORY_CATEGORIES, currencies__isnull=False)
        .prefetch_related("countries", "currencies")
        .distinct()
    )
    candidate_limit = min(limit * 2, 16)
    return tuple(
        moment
        for moment in queryset[:candidate_limit]
        if is_valid_provenance_url(moment.source_url)
    )[:limit]


def currency_era_links(
    *,
    country_codes: tuple[str, ...],
    currency_codes: tuple[str, ...],
    selected_date: date,
) -> tuple[CountryCurrency, ...]:
    if not country_codes or not currency_codes:
        return ()

    # Keep the explicitly selected currencies plus each country's primary-currency
    # timeline up to the selected date. The story composer can therefore expose a
    # reviewed previous-currency chapter without a second query or invented history.
    return tuple(
        CountryCurrency.objects.filter(country__iso2__in=country_codes)
        .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=selected_date))
        .filter(Q(currency__code__in=currency_codes) | Q(is_primary=True))
        .select_related("country", "currency")
        .order_by("country__name", "-is_primary", "-valid_from", "-valid_to")
    )


@dataclass(frozen=True, slots=True)
class PurchaseEquivalent:
    minimum_count: Decimal
    maximum_count: Decimal
    status: str


@dataclass(frozen=True, slots=True)
class PaymentContext:
    summary: str
    payment_customs: str
    cash_usage: str
    tipping: str
    atm_notes: str
    dcc_warning: str
    source_name: str
    source_url: str
    verified_at: datetime


@dataclass(frozen=True, slots=True)
class TypicalPriceContext:
    label: str
    category: str
    city: str
    country_name: str
    currency_code: str
    currency_minor_units: int
    amount_low: Decimal
    amount_high: Decimal | None
    observed_at: date
    source_class: str
    confidence: str
    source_name: str
    source_url: str
    equivalent: PurchaseEquivalent
    city_slug: str = ""
    detail: str = ""

    @property
    def scope_label(self) -> str:
        return local_name(self.city) or _("%(name)s, whole country") % {
            "name": local_name(self.country_name)
        }


@dataclass(frozen=True, slots=True)
class DestinationContext:
    country_code: str
    country_name: str
    as_of: date
    payment: PaymentContext | None
    prices: tuple[TypicalPriceContext, ...]
    economic: EconomicContext | None = None
    calendar: CalendarContext | None = None
    city_slug: str = ""
    city_name: str = ""

    @property
    def has_content(self) -> bool:
        return (
            self.payment is not None
            or bool(self.prices)
            or self.economic is not None
            or self.calendar is not None
        )


def calculate_purchase_equivalent(
    converted_amount: Decimal,
    price_low: Decimal,
    price_high: Decimal | None = None,
) -> PurchaseEquivalent:
    if converted_amount < 0:
        raise ValueError("Converted amount cannot be negative.")
    if price_low <= 0:
        raise ValueError("Typical price lower bound must be positive.")
    if price_high is not None and price_high < price_low:
        raise ValueError("Typical price upper bound cannot be below the lower bound.")

    effective_high = price_high or price_low
    minimum_count = converted_amount / effective_high
    maximum_count = converted_amount / price_low

    if converted_amount == 0:
        status = "zero"
    elif maximum_count < 1:
        status = "below_one"
    elif minimum_count < 1:
        status = "up_to"
    elif price_high is None or minimum_count == maximum_count:
        status = "single"
    else:
        status = "range"

    return PurchaseEquivalent(
        minimum_count=minimum_count,
        maximum_count=maximum_count,
        status=status,
    )


def current_reviewed_prices(*, as_of: date) -> QuerySet[TypicalPrice]:
    """Published, checked, sourced prices that are still recent enough to show."""

    return (
        TypicalPrice.objects.filter(
            is_published=True,
            verified_at__isnull=False,
            observed_at__gte=as_of - PRICE_CONTEXT_MAX_AGE,
            observed_at__lte=as_of,
        )
        .exclude(source_name="")
        .exclude(source_url="")
        .select_related("country", "currency", "city_ref")
    )


def reviewed_price_rows(*, as_of: date) -> QuerySet[TypicalPrice]:
    """The same prices in the order they are shown, the newest of each first."""

    return current_reviewed_prices(as_of=as_of).order_by(
        "display_order", "city", "label", "-observed_at", "pk"
    )


def has_usable_source(row: TypicalPrice) -> bool:
    return bool(row.source_name.strip()) and is_valid_provenance_url(row.source_url)


def typical_price_context(row: TypicalPrice, *, converted_amount: Decimal) -> TypicalPriceContext:
    return TypicalPriceContext(
        label=local_text(row.label),
        category=row.category,
        city=row.city_ref.name if row.city_ref_id is not None else row.city,
        country_name=row.country.name,
        currency_code=row.currency.code,
        currency_minor_units=row.currency.minor_units,
        amount_low=row.amount_low,
        amount_high=row.amount_high,
        observed_at=row.observed_at,
        source_class=row.source_class,
        confidence=row.confidence,
        source_name=row.source_name,
        source_url=row.source_url,
        equivalent=calculate_purchase_equivalent(
            converted_amount,
            row.amount_low,
            row.amount_high,
        ),
        city_slug=row.city_ref.slug if row.city_ref_id is not None else "",
        detail=local_text(row.detail),
    )


def select_typical_prices(
    *,
    country: Country,
    city: City | None,
    currency_code: str,
    converted_amount: Decimal,
    as_of: date,
    limit: int,
    rows: Iterable[TypicalPrice] | None = None,
) -> tuple[TypicalPriceContext, ...]:
    """The newest reviewed price of each kind for one place, a city's own before the national.

    A list of many places reads `reviewed_price_rows` once and gives them as ``rows``.
    """

    if rows is None:
        rows = reviewed_price_rows(as_of=as_of).filter(country=country)
    code = currency_code.upper()
    rows = [row for row in rows if row.country_id == country.pk and row.currency.code == code]
    national_rows = [row for row in rows if row.city_ref_id is None and not row.city]
    if city is not None:
        candidate_rows = [row for row in rows if row.city_ref_id == city.pk] + national_rows
    elif main := main_city_slug(country.iso2):
        candidate_rows = [
            row for row in rows if (row.city_ref.slug == main if row.city_ref else not row.city)
        ]
    else:
        candidate_rows = [row for row in rows if row.city_ref_id is not None or not row.city]

    selected_rows = []
    selected_categories: set[str] = set()
    for row in candidate_rows:
        if row.category in selected_categories:
            continue
        if not has_usable_source(row):
            continue
        selected_rows.append(row)
        selected_categories.add(row.category)
        if len(selected_rows) >= limit:
            break

    return tuple(
        typical_price_context(row, converted_amount=converted_amount) for row in selected_rows
    )


def reviewed_profiles() -> QuerySet[CulturalProfile]:
    return (
        CulturalProfile.objects.filter(is_published=True, verified_at__isnull=False)
        .exclude(source_name="")
        .exclude(source_url="")
    )


def payment_context(profile: CulturalProfile | None) -> PaymentContext | None:
    """How people pay, when the profile names a source that can be opened."""

    if (
        profile is None
        or profile.verified_at is None
        or not profile.source_name.strip()
        or not is_valid_provenance_url(profile.source_url)
    ):
        return None
    return PaymentContext(
        summary=profile.summary,
        payment_customs=profile.payment_customs,
        cash_usage=profile.cash_usage,
        tipping=profile.tipping,
        atm_notes=profile.atm_notes,
        dcc_warning=profile.dcc_warning,
        source_name=profile.source_name,
        source_url=profile.source_url,
        verified_at=profile.verified_at,
    )


def build_destination_context(
    *,
    country_code: str,
    converted_amount: Decimal,
    quote_currency: str,
    as_of: date | None = None,
    price_limit: int = 3,
    city_slug: str = "",
    holiday_days: int = 30,
    wider_facts: bool = True,
) -> DestinationContext | None:
    """Everything checked about one place.

    A list of many places leaves out the economy and the holidays with ``wider_facts=False``.
    """

    if not country_code:
        return None
    if not 1 <= price_limit <= MAX_PRICE_KINDS:
        raise ValueError("Destination price limit must be between 1 and 8.")

    country = Country.objects.filter(iso2=country_code.upper(), is_active=True).first()
    if country is None:
        return None

    selected_date = as_of or timezone.localdate()
    normalized_city_slug = city_slug.strip().lower()
    city = None
    if normalized_city_slug:
        city = City.objects.filter(
            country=country,
            slug=normalized_city_slug,
            is_active=True,
        ).first()
        if city is None:
            raise ValueError("Destination city is not available for the selected country.")

    profile = reviewed_profiles().filter(country=country).first()

    prices = select_typical_prices(
        country=country,
        city=city,
        currency_code=quote_currency,
        converted_amount=converted_amount,
        as_of=selected_date,
        limit=price_limit,
    )

    return DestinationContext(
        country_code=country.iso2,
        country_name=country.name,
        as_of=selected_date,
        payment=payment_context(profile),
        prices=prices,
        economic=(
            build_economic_context(country=country, as_of=selected_date) if wider_facts else None
        ),
        calendar=(
            build_calendar_context(
                country=country,
                as_of=selected_date,
                window_days=holiday_days,
                limit=3 if holiday_days <= 30 else 6,
                region=holiday_region(country.iso2, city.slug) if city is not None else "",
            )
            if wider_facts
            else None
        ),
        city_slug=city.slug if city is not None else "",
        city_name=city.name if city is not None else "",
    )
