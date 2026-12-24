from __future__ import annotations

from datetime import date
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import MaxLengthValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.common.country_text import local_name
from apps.culture.price_quality import (
    TypicalPriceQualityInput,
    TypicalPriceUnit,
    canonical_unit_for_category,
    evaluate_typical_price_quality,
    normalize_price_label,
    normalized_duplicate_identity,
)
from apps.culture.provenance import ProvenanceUrlError, validate_provenance_url


class StoryMomentCategory(models.TextChoices):
    CURRENCY_INTRODUCTION = "currency_introduction", gettext_lazy("Currency introduction")
    CURRENCY_RETIREMENT = "currency_retirement", gettext_lazy("Currency retirement")
    REDENOMINATION = "redenomination", gettext_lazy("Redenomination")
    MONETARY_UNION = "monetary_union", gettext_lazy("Monetary union")
    CASH_CHANGEOVER = "cash_changeover", gettext_lazy("Cash changeover")
    CENTRAL_BANK = "central_bank", gettext_lazy("Central bank")
    NAME_ORIGIN = "name_origin", gettext_lazy("Origin of the name")
    CULTURAL_MONEY_FACT = "cultural_money_fact", gettext_lazy("Cultural money fact")
    SOURCED_ECONOMIC_CONTEXT = "sourced_economic_context", gettext_lazy("Sourced economic context")


class StorySourceKind(models.TextChoices):
    OFFICIAL = "official", gettext_lazy("Official public source")
    INSTITUTION = "institution", gettext_lazy("Institution / archive")
    WIKIDATA = "wikidata", gettext_lazy("Wikidata")
    MANUAL = "manual", gettext_lazy("Manual curated source")


class StoryMomentStatus(models.TextChoices):
    CANDIDATE = "candidate", gettext_lazy("Candidate")
    NEEDS_REVIEW = "needs_review", gettext_lazy("Needs review")
    APPROVED = "approved", gettext_lazy("Approved")
    PUBLISHED = "published", gettext_lazy("Published")
    RETIRED = "retired", gettext_lazy("Retired")
    REJECTED = "rejected", gettext_lazy("Rejected")


class StoryDatePrecision(models.TextChoices):
    EXACT_DAY = "exact_day", gettext_lazy("Exact day")
    MONTH = "month", gettext_lazy("Month")
    YEAR = "year", gettext_lazy("Year")
    RANGE = "range", gettext_lazy("Range")
    ERA = "era", gettext_lazy("Era")
    UNKNOWN = "unknown", gettext_lazy("Unknown")


class StoryMomentQuerySet(models.QuerySet):
    def published(self) -> StoryMomentQuerySet:
        return self.filter(status=StoryMomentStatus.PUBLISHED)

    def relevant_on(self, selected_date: date, *, historical: bool) -> StoryMomentQuerySet:
        if not historical:
            return self
        return self.filter(start_date__isnull=False, start_date__lte=selected_date).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=selected_date)
        )


class StoryMoment(models.Model):
    category = models.CharField(max_length=32, choices=StoryMomentCategory.choices)
    title = models.CharField(max_length=240)
    summary = models.TextField(validators=[MaxLengthValidator(2000)])
    countries = models.ManyToManyField(
        "countries.Country",
        blank=True,
        related_name="story_moments",
    )
    currencies = models.ManyToManyField(
        "countries.Currency",
        blank=True,
        related_name="story_moments",
    )

    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    date_precision = models.CharField(
        max_length=16,
        choices=StoryDatePrecision.choices,
        default=StoryDatePrecision.UNKNOWN,
    )

    source_kind = models.CharField(max_length=24, choices=StorySourceKind.choices)
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(max_length=700)
    # A surprising claim needs a second source that does not repeat the first.
    second_source_name = models.CharField(max_length=200, blank=True)
    second_source_url = models.URLField(max_length=700, blank=True)
    external_id = models.CharField(max_length=120, blank=True)
    source_published_at = models.DateField(null=True, blank=True)
    source_retrieved_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    relevance_weight = models.PositiveSmallIntegerField(
        default=50,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    supports_causality = models.BooleanField(default=False)
    causal_support_note = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=StoryMomentStatus.choices,
        default=StoryMomentStatus.CANDIDATE,
        db_index=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StoryMomentQuerySet.as_manager()

    class Meta:
        ordering = ("-relevance_weight", "-start_date", "title")
        constraints = [
            models.CheckConstraint(
                condition=Q(start_date__isnull=True)
                | Q(end_date__isnull=True)
                | Q(end_date__gte=models.F("start_date")),
                name="story_moment_valid_date_range",
            ),
            models.UniqueConstraint(
                fields=("source_kind", "external_id"),
                condition=~Q(external_id=""),
                name="story_unique_external_identity",
            ),
        ]

    _IMMUTABLE_EDITORIAL_FIELDS = (
        "category",
        "title",
        "summary",
        "start_date",
        "end_date",
        "date_precision",
        "source_kind",
        "source_name",
        "source_url",
        "second_source_name",
        "second_source_url",
        "external_id",
        "source_published_at",
        "source_retrieved_at",
        "verified_at",
        "relevance_weight",
        "supports_causality",
        "causal_support_note",
    )

    def clean(self) -> None:
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "Story end_date cannot precede start_date."})
        if self.start_date and self.date_precision == StoryDatePrecision.UNKNOWN:
            raise ValidationError(
                {"date_precision": "Dated story moments require explicit temporal precision."}
            )
        if not self.start_date and self.end_date:
            raise ValidationError({"start_date": "end_date requires start_date."})

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk:
            current = (
                StoryMoment.objects.filter(pk=self.pk)
                .values("status", *self._IMMUTABLE_EDITORIAL_FIELDS)
                .first()
            )
            if current and current["status"] in {
                StoryMomentStatus.PUBLISHED,
                StoryMomentStatus.RETIRED,
            }:
                changed = [
                    field_name
                    for field_name in self._IMMUTABLE_EDITORIAL_FIELDS
                    if current[field_name] != getattr(self, field_name)
                ]
                if changed:
                    raise ValidationError(
                        "Published or retired story content is immutable; create a new reviewed "
                        "story version instead."
                    )
                if current["status"] == StoryMomentStatus.PUBLISHED and self.status not in {
                    StoryMomentStatus.PUBLISHED,
                    StoryMomentStatus.RETIRED,
                }:
                    raise ValidationError("Published stories may only transition to retired.")
                if (
                    current["status"] == StoryMomentStatus.RETIRED
                    and self.status != StoryMomentStatus.RETIRED
                ):
                    raise ValidationError("Retired stories are immutable.")
        super().save(*args, **kwargs)

    @property
    def is_published(self) -> bool:
        return self.status == StoryMomentStatus.PUBLISHED

    def __str__(self) -> str:
        return f"{self.title} [{self.category}]"


class CashLevel(models.TextChoices):
    """How much a visitor needs cash, in the words of the reviewed source."""

    OFTEN = "often", gettext_lazy("Cash is often needed")
    SOME = "some", gettext_lazy("Carry a little cash")
    RARE = "rare", gettext_lazy("Cash is rarely needed")


class CulturalProfile(models.Model):
    country = models.OneToOneField(
        "countries.Country",
        on_delete=models.CASCADE,
        related_name="cultural_profile",
    )
    summary = models.TextField(blank=True, validators=[MaxLengthValidator(1200)])
    cash_level = models.CharField(
        max_length=8,
        blank=True,
        choices=CashLevel.choices,
        help_text=gettext_lazy(
            "Only what the source says. Leave it empty when the source gives no clear advice."
        ),
    )
    payment_customs = models.TextField(blank=True, validators=[MaxLengthValidator(1200)])
    cash_usage = models.TextField(blank=True, validators=[MaxLengthValidator(1200)])
    tipping = models.TextField(blank=True, validators=[MaxLengthValidator(1200)])
    atm_notes = models.TextField(blank=True, validators=[MaxLengthValidator(1200)])
    dcc_warning = models.TextField(blank=True, validators=[MaxLengthValidator(1200)])
    source_name = models.CharField(max_length=200, blank=True)
    source_url = models.URLField(max_length=700, blank=True)
    source_notes = models.TextField(blank=True, validators=[MaxLengthValidator(2000)])
    verified_at = models.DateTimeField(null=True, blank=True)
    is_published = models.BooleanField(default=False, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("country__name",)

    def clean(self) -> None:
        super().clean()
        if not self.is_published:
            return
        if not self.source_name.strip() or not self.source_url.strip() or self.verified_at is None:
            raise ValidationError(
                "Published cultural profiles require source name, HTTPS source URL and verification."
            )
        try:
            validate_provenance_url(self.source_url)
        except ProvenanceUrlError as exc:
            raise ValidationError({"source_url": str(exc)}) from exc
        if not any(
            value.strip()
            for value in (
                self.summary,
                self.payment_customs,
                self.cash_usage,
                self.tipping,
                self.atm_notes,
                self.dcc_warning,
            )
        ):
            raise ValidationError(
                "Published cultural profiles require at least one guidance field."
            )

    def __str__(self) -> str:
        return _("%(name)s payment context") % {"name": local_name(self.country.name)}


class TypicalPriceCategory(models.TextChoices):
    COFFEE = "coffee", gettext_lazy("Coffee")
    CASUAL_MEAL = "casual_meal", gettext_lazy("Casual meal")
    BURGER = "burger", gettext_lazy("Big Mac")
    TRANSIT = "transit", gettext_lazy("Transit")
    GROCERIES = "groceries", gettext_lazy("Groceries")
    MUSEUM = "museum", gettext_lazy("Museum")
    TAXI = "taxi", gettext_lazy("Taxi")
    LODGING = "lodging", gettext_lazy("Hotel night")
    OTHER = "other", gettext_lazy("Other")


class TypicalPriceConfidence(models.TextChoices):
    LOW = "low", gettext_lazy("Low")
    MEDIUM = "medium", gettext_lazy("Medium")
    HIGH = "high", gettext_lazy("High")


class TypicalPriceSourceClass(models.TextChoices):
    AUTHORITATIVE = "authoritative", gettext_lazy("Authoritative")
    CURATED_FACTUAL = "curated_factual", gettext_lazy("Curated factual")
    APPROXIMATE_CONTEXTUAL = "approximate_contextual", gettext_lazy("Approximate contextual")


class TypicalPrice(models.Model):
    country = models.ForeignKey(
        "countries.Country",
        on_delete=models.CASCADE,
        related_name="typical_prices",
    )
    city = models.CharField(max_length=120, blank=True)
    city_ref = models.ForeignKey(
        "countries.City",
        on_delete=models.PROTECT,
        related_name="typical_prices",
        null=True,
        blank=True,
    )
    category = models.CharField(max_length=24, choices=TypicalPriceCategory.choices)
    unit = models.CharField(max_length=16, choices=TypicalPriceUnit.choices)
    label = models.CharField(max_length=160)
    amount_low = models.DecimalField(max_digits=12, decimal_places=2)
    amount_high = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.ForeignKey(
        "countries.Currency",
        on_delete=models.PROTECT,
        related_name="typical_prices",
    )
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(max_length=700)
    observed_at = models.DateField()
    verified_at = models.DateTimeField(null=True, blank=True)
    source_class = models.CharField(
        max_length=24,
        choices=TypicalPriceSourceClass.choices,
        default=TypicalPriceSourceClass.APPROXIMATE_CONTEXTUAL,
    )
    confidence = models.CharField(
        max_length=12,
        choices=TypicalPriceConfidence.choices,
        default=TypicalPriceConfidence.MEDIUM,
    )
    detail = models.CharField(
        max_length=160,
        blank=True,
        help_text=gettext_lazy(
            "Shown under the name: what exactly is priced, such as the season or the distance."
        ),
    )
    notes = models.TextField(blank=True, validators=[MaxLengthValidator(1200)])
    display_order = models.PositiveSmallIntegerField(default=100)
    is_published = models.BooleanField(default=False, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("display_order", "city", "label", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(amount_low__gt=0),
                name="typical_price_low_positive",
            ),
            models.CheckConstraint(
                condition=Q(amount_high__isnull=True) | Q(amount_high__gte=models.F("amount_low")),
                name="typical_price_range_ordered",
            ),
            models.UniqueConstraint(
                fields=("country", "city", "category", "label", "observed_at"),
                name="typical_price_observation_identity",
            ),
            models.CheckConstraint(
                condition=(
                    Q(category=TypicalPriceCategory.COFFEE, unit=TypicalPriceUnit.SERVING)
                    | Q(category=TypicalPriceCategory.CASUAL_MEAL, unit=TypicalPriceUnit.MEAL)
                    | Q(category=TypicalPriceCategory.TRANSIT, unit=TypicalPriceUnit.RIDE)
                    | Q(category=TypicalPriceCategory.GROCERIES, unit=TypicalPriceUnit.BASKET)
                    | Q(category=TypicalPriceCategory.MUSEUM, unit=TypicalPriceUnit.TICKET)
                    | Q(category=TypicalPriceCategory.TAXI, unit=TypicalPriceUnit.TRIP)
                    | Q(category=TypicalPriceCategory.LODGING, unit=TypicalPriceUnit.NIGHT)
                    | Q(category=TypicalPriceCategory.BURGER, unit=TypicalPriceUnit.ITEM)
                    | Q(category=TypicalPriceCategory.OTHER, unit=TypicalPriceUnit.ITEM)
                ),
                name="typical_price_category_unit",
            ),
            models.CheckConstraint(
                condition=Q(is_published=False) | Q(city="") | Q(city_ref__isnull=False),
                name="typical_price_published_city_is_canonical",
            ),
            models.UniqueConstraint(
                fields=("country", "city_ref", "category", "unit", "label", "observed_at"),
                condition=Q(city_ref__isnull=False),
                name="typical_price_city_observation_identity",
            ),
            models.UniqueConstraint(
                fields=("country", "category", "unit", "label", "observed_at"),
                condition=Q(city_ref__isnull=True, city=""),
                name="typical_price_national_observation_identity",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        from apps.countries.models import CountryCurrency

        country_code = self.country.iso2 if self.country_id is not None else ""
        currency_code = self.currency.code if self.currency_id is not None else ""
        city_slug = ""
        city_country_code = ""
        city_active = False
        if self.city_ref_id is not None:
            city_slug = self.city_ref.slug
            city_country_code = self.city_ref.country.iso2
            city_active = self.city_ref.is_active

        current_primary_currency_code = ""
        if self.country_id is not None:
            current_link = (
                CountryCurrency.objects.current()
                .primary()
                .filter(country_id=self.country_id)
                .select_related("currency")
                .first()
            )
            if current_link is not None:
                current_primary_currency_code = current_link.currency.code

        issues = evaluate_typical_price_quality(
            TypicalPriceQualityInput(
                category=self.category,
                unit=self.unit,
                amount_low=self.amount_low,
                amount_high=self.amount_high,
                country_code=country_code,
                currency_code=currency_code,
                current_primary_currency_code=current_primary_currency_code,
                city_text=self.city,
                city_slug=city_slug,
                city_country_code=city_country_code,
                city_active=city_active,
                source_name=self.source_name,
                source_url=self.source_url,
                observed_at=self.observed_at,
                verified_at=self.verified_at,
                is_published=self.is_published,
                detail=self.detail,
            ),
            today=timezone.localdate(),
        )
        errors: dict[str, list[str]] = {}
        for issue in issues:
            errors.setdefault(issue.field, []).append(issue.message)

        if (
            self.country_id is not None
            and self.observed_at is not None
            and self.category
            and self.unit
            and self.label
        ):
            identity = normalized_duplicate_identity(
                country_code=country_code,
                city_slug=city_slug,
                category=self.category,
                unit=self.unit,
                label=self.label,
                observed_at=self.observed_at,
            )
            candidates = TypicalPrice.objects.filter(
                country_id=self.country_id,
                category=self.category,
                unit=self.unit,
                observed_at=self.observed_at,
            )
            if self.pk is not None:
                candidates = candidates.exclude(pk=self.pk)
            candidates = (
                candidates.filter(city_ref_id=self.city_ref_id)
                if self.city_ref_id is not None
                else candidates.filter(city_ref__isnull=True, city="")
            )
            for candidate in candidates.only(
                "country_id",
                "city_ref_id",
                "city",
                "category",
                "unit",
                "label",
                "observed_at",
            ).select_related("country", "city_ref"):
                candidate_identity = normalized_duplicate_identity(
                    country_code=candidate.country.iso2,
                    city_slug=candidate.city_ref.slug if candidate.city_ref_id is not None else "",
                    category=candidate.category,
                    unit=candidate.unit,
                    label=candidate.label,
                    observed_at=candidate.observed_at,
                )
                if candidate_identity == identity:
                    errors.setdefault("__all__", []).append(
                        _(
                            "Duplicate typical-price observation for the same canonical scope, "
                            "category, unit, label and observation date."
                        )
                    )
                    break

        if errors:
            raise ValidationError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.label = normalize_price_label(self.label)
        self.source_name = normalize_price_label(self.source_name)
        self.detail = normalize_price_label(self.detail)
        canonical_unit = canonical_unit_for_category(self.category)
        if canonical_unit is not None and not self.unit:
            self.unit = canonical_unit
        if self.city_ref_id is not None:
            self.city = normalize_price_label(self.city_ref.name)
        super().save(*args, **kwargs)

    @property
    def scope_label(self) -> str:
        if self.city_ref_id is not None:
            return local_name(self.city_ref.name)
        return local_name(self.city) or _("%(name)s, whole country") % {
            "name": local_name(self.country.name)
        }

    def __str__(self) -> str:
        return f"{self.country.iso2} · {self.label}"


class EconomicObservationSource(models.TextChoices):
    WORLD_BANK = "world_bank", gettext_lazy("World Bank")
    EUROSTAT = "eurostat", gettext_lazy("Eurostat")


class EconomicIndicator(models.TextChoices):
    INFLATION_YOY = "inflation_yoy", gettext_lazy("Consumer price inflation, year over year")
    PRICE_LEVEL_INDEX = "price_level_index", gettext_lazy("Comparative price level index")


class EconomicObservationFrequency(models.TextChoices):
    MONTHLY = "monthly", gettext_lazy("Monthly")
    ANNUAL = "annual", gettext_lazy("Annual")


class EconomicObservationStatus(models.TextChoices):
    FINAL = "final", gettext_lazy("Final")
    PRELIMINARY = "preliminary", gettext_lazy("Preliminary")
    ESTIMATE = "estimate", gettext_lazy("Estimate")
    UNKNOWN = "unknown", gettext_lazy("Unknown")


class EconomicObservation(models.Model):
    """Authoritative macro context kept separate from FX and merchant-price truth."""

    country = models.ForeignKey(
        "countries.Country",
        on_delete=models.CASCADE,
        related_name="economic_observations",
    )
    source = models.CharField(max_length=24, choices=EconomicObservationSource.choices)
    indicator = models.CharField(max_length=32, choices=EconomicIndicator.choices)
    category = models.CharField(max_length=64, default="all_items")
    value = models.DecimalField(max_digits=18, decimal_places=6)
    unit = models.CharField(max_length=48)
    benchmark_label = models.CharField(max_length=120, blank=True)
    period_start = models.DateField()
    frequency = models.CharField(
        max_length=12,
        choices=EconomicObservationFrequency.choices,
    )
    observation_status = models.CharField(
        max_length=16,
        choices=EconomicObservationStatus.choices,
        default=EconomicObservationStatus.UNKNOWN,
    )
    source_dataset = models.CharField(max_length=120)
    source_name = models.CharField(max_length=120)
    source_url = models.URLField(max_length=700)
    source_retrieved_at = models.DateTimeField()
    is_published = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("country__name", "indicator", "-period_start", "source")
        constraints = [
            models.UniqueConstraint(
                fields=("country", "source", "indicator", "category", "period_start"),
                name="economic_observation_identity",
            ),
            models.CheckConstraint(
                condition=~Q(unit=""),
                name="economic_observation_unit_required",
            ),
            models.CheckConstraint(
                condition=~Q(source_dataset=""),
                name="economic_observation_dataset_required",
            ),
            models.CheckConstraint(
                condition=~Q(source_name=""),
                name="economic_observation_source_name_required",
            ),
        ]
        indexes = [
            models.Index(
                fields=("country", "indicator", "-period_start"),
                name="culture_econ_ctry_ind_idx",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        errors: dict[str, str] = {}
        if not self.category.strip():
            errors["category"] = _("Economic observation category is required.")
        if not self.unit.strip():
            errors["unit"] = _("Economic observation unit is required.")
        if not self.source_dataset.strip():
            errors["source_dataset"] = _("Economic observation dataset is required.")
        if not self.source_name.strip():
            errors["source_name"] = _("Economic observation source name is required.")
        try:
            validate_provenance_url(self.source_url)
        except ProvenanceUrlError as exc:
            errors["source_url"] = str(exc)
        if self.period_start > timezone.localdate():
            errors["period_start"] = _("Economic observation period cannot begin in the future.")
        if errors:
            raise ValidationError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.category = normalize_price_label(self.category).lower().replace(" ", "_")
        self.unit = normalize_price_label(self.unit)
        self.source_dataset = normalize_price_label(self.source_dataset)
        self.source_name = normalize_price_label(self.source_name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return (
            f"{self.country.iso2} · {self.indicator} · {self.value} "
            f"({self.source}, {self.period_start})"
        )


class PublicHolidayObservation(models.Model):
    """Cached public-holiday evidence with explicit national/subdivision scope."""

    country = models.ForeignKey(
        "countries.Country",
        on_delete=models.CASCADE,
        related_name="public_holiday_observations",
    )
    date = models.DateField()
    name = models.CharField(max_length=200)
    national_holiday = models.BooleanField(default=True)
    subdivision_codes = models.JSONField(default=list, blank=True)
    holiday_types = models.JSONField(default=list, blank=True)
    source_name = models.CharField(max_length=120)
    source_url = models.URLField(max_length=700)
    source_retrieved_at = models.DateTimeField()
    is_published = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("country__name", "date", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("country", "date", "name"),
                name="public_holiday_observation_identity",
            ),
            models.CheckConstraint(
                condition=~Q(name=""),
                name="public_holiday_name_required",
            ),
            models.CheckConstraint(
                condition=~Q(source_name=""),
                name="public_holiday_source_name_required",
            ),
        ]
        indexes = [
            models.Index(
                fields=("country", "date"),
                name="culture_holiday_ctry_date",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        errors: dict[str, str] = {}
        self.name = normalize_price_label(self.name)
        self.source_name = normalize_price_label(self.source_name)

        if not self.name:
            errors["name"] = _("Public holiday name is required.")
        if not self.source_name:
            errors["source_name"] = _("Public holiday source name is required.")

        if not isinstance(self.subdivision_codes, list):
            errors["subdivision_codes"] = _("Subdivision codes must be a list.")
        else:
            normalized_subdivisions: list[str] = []
            for value in self.subdivision_codes:
                code = str(value).strip().upper()
                if (
                    len(code) < 4
                    or len(code) > 8
                    or "-" not in code
                    or not all(part.isascii() and part.isalnum() for part in code.split("-", 1))
                ):
                    errors["subdivision_codes"] = _(
                        "Subdivision codes must use compact ISO 3166-2 style values."
                    )
                    break
                normalized_subdivisions.append(code)
            self.subdivision_codes = sorted(set(normalized_subdivisions))

        if not isinstance(self.holiday_types, list):
            errors["holiday_types"] = _("Holiday types must be a list.")
        else:
            normalized_types: list[str] = []
            for value in self.holiday_types:
                holiday_type = normalize_price_label(str(value))
                if not holiday_type or len(holiday_type) > 40:
                    errors["holiday_types"] = _("Holiday types must be short non-empty labels.")
                    break
                normalized_types.append(holiday_type)
            self.holiday_types = sorted(set(normalized_types))

        try:
            validate_provenance_url(self.source_url)
        except ProvenanceUrlError as exc:
            errors["source_url"] = str(exc)

        if errors:
            raise ValidationError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name = normalize_price_label(self.name)
        self.source_name = normalize_price_label(self.source_name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        scope = "national" if self.national_holiday else "subdivision"
        return f"{self.country.iso2} · {self.date} · {self.name} ({scope})"


class FamilySumReport(models.Model):
    """A shared family sum somebody asked us to look at. Written only when a person reports it."""

    token_digest = models.CharField(max_length=64, unique=True, editable=False)
    # The signed link itself, so a moderator can read what was reported.
    token = models.TextField(editable=False)
    reports = models.PositiveIntegerField(default=1, editable=False)
    words_hidden = models.BooleanField(
        default=True,
        help_text=gettext_lazy(
            "Hidden words are replaced by a short notice; the sum itself stays visible."
        ),
    )
    first_reported_at = models.DateTimeField(auto_now_add=True)
    last_reported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-last_reported_at",)

    def __str__(self) -> str:
        return _("Family sum %(token_digest)s") % {"token_digest": self.token_digest[:12]}
