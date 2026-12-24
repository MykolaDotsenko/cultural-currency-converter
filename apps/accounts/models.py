from __future__ import annotations

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy


class PreferredLanguage(models.TextChoices):
    ENGLISH = "en", gettext_lazy("English")
    FINNISH = "fi", gettext_lazy("Finnish")
    UKRAINIAN = "uk", gettext_lazy("Ukrainian")


class AnswerDetail(models.TextChoices):
    CONCISE = "concise", gettext_lazy("Concise")
    BALANCED = "balanced", gettext_lazy("Balanced")
    DETAILED = "detailed", gettext_lazy("Detailed")


class TravelStyle(models.TextChoices):
    BALANCED = "balanced", gettext_lazy("Balanced")
    BUDGET = "budget", gettext_lazy("Budget-conscious")
    COMFORT = "comfort", gettext_lazy("Comfort-first")


class VerifiedRecoveryEmail(models.Model):
    """User-owned recovery email whose ownership must be proven before use.

    No live recovery route or email sender consumes this model yet.
    A pending address never unlocks password reset or account takeover.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recovery_email_identity",
    )
    email = models.EmailField(max_length=254)
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_nonce = models.UUIDField(default=uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=models.Q(verified_at__isnull=False),
                name="unique_verified_recovery_email_ci",
            ),
            models.CheckConstraint(
                condition=models.Q(verified_at__isnull=True) | ~models.Q(email=""),
                name="verified_recovery_email_nonempty",
            ),
        ]

    @property
    def is_verified(self) -> bool:
        return self.verified_at is not None

    def save(self, *args, **kwargs) -> None:
        # Normalize only an explicitly proposed contact address; never
        # import auth.User.email, which was historically unverified.
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        # Keep addresses out of admin/log reprs.
        return _("User %(user_id)s: recovery email %(pending)s") % {
            "user_id": self.user_id,
            "pending": "verified" if self.is_verified else "pending",
        }


class AccountPreferences(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="account_preferences",
    )
    sync_recent_history = models.BooleanField(default=False)
    preferred_language = models.CharField(
        max_length=5,
        choices=PreferredLanguage.choices,
        default=PreferredLanguage.ENGLISH,
    )
    answer_detail = models.CharField(
        max_length=12,
        choices=AnswerDetail.choices,
        default=AnswerDetail.BALANCED,
    )
    travel_style = models.CharField(
        max_length=16,
        choices=TravelStyle.choices,
        default=TravelStyle.BALANCED,
    )
    home_currency = models.ForeignKey(
        "countries.Currency",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        home = self.home_currency_id or "unset"
        return _(
            "%(user_id)s: recent_history=%(sync_recent_history)s, home=%(home)s, "
            "language=%(preferred_language)s, detail=%(answer_detail)s, "
            "travel_style=%(travel_style)s"
        ) % {
            "user_id": self.user_id,
            "sync_recent_history": self.sync_recent_history,
            "home": home,
            "preferred_language": self.preferred_language,
            "answer_detail": self.answer_detail,
            "travel_style": self.travel_style,
        }


class PaymentFeeProfile(models.Model):
    """Explicit reusable payment assumptions scoped to one exact currency pair."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payment_fee_profiles",
    )
    name = models.CharField(max_length=80)
    source_currency = models.ForeignKey(
        "countries.Currency",
        on_delete=models.PROTECT,
        related_name="+",
    )
    destination_currency = models.ForeignKey(
        "countries.Currency",
        on_delete=models.PROTECT,
        related_name="+",
    )
    fx_markup_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    source_fixed_fee = models.DecimalField(max_digits=40, decimal_places=12, default=0)
    destination_fixed_fee = models.DecimalField(max_digits=40, decimal_places=12, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("user", "name", "source_currency", "destination_currency"),
                name="unique_user_payment_fee_profile_pair_name",
            ),
            models.CheckConstraint(
                condition=~models.Q(source_currency=models.F("destination_currency")),
                name="payment_fee_profile_currencies_differ",
            ),
            models.CheckConstraint(
                condition=models.Q(fx_markup_percent__gte=0, fx_markup_percent__lte=25),
                name="payment_fee_profile_markup_range",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    source_fixed_fee__gte=0,
                    source_fixed_fee__lte=1_000_000_000,
                ),
                name="payment_fee_profile_source_fee_range",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    destination_fixed_fee__gte=0,
                    destination_fixed_fee__lte=1_000_000_000,
                ),
                name="payment_fee_profile_destination_fee_range",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.user_id}:{self.name} {self.source_currency_id}->{self.destination_currency_id}"
        )


class BudgetPreset(models.Model):
    """Explicit reusable Budget Interpretation assumptions owned by one account."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="budget_presets",
    )
    name = models.CharField(max_length=80)
    duration_days = models.PositiveSmallIntegerField()
    travelers = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("user", "name"),
                name="unique_user_budget_preset_name",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_days__gte=1, duration_days__lte=365),
                name="budget_preset_duration_range",
            ),
            models.CheckConstraint(
                condition=models.Q(travelers__gte=1, travelers__lte=20),
                name="budget_preset_travelers_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.name} · {self.duration_days}d/{self.travelers}p"


class BudgetPresetItem(models.Model):
    preset = models.ForeignKey(
        BudgetPreset,
        on_delete=models.CASCADE,
        related_name="items",
    )
    category = models.CharField(max_length=24)
    units_per_person_per_day = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        ordering = ("category", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("preset", "category"),
                name="unique_budget_preset_category",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    category__in=(
                        "coffee",
                        "casual_meal",
                        "burger",
                        "transit",
                        "groceries",
                        "museum",
                        "taxi",
                        "lodging",
                        "other",
                    ),
                ),
                name="budget_preset_category_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    units_per_person_per_day__gt=0,
                    units_per_person_per_day__lte=100,
                ),
                name="budget_preset_units_range",
            ),
        ]

    @property
    def category_label(self) -> str:
        from apps.culture.price_list import category_name

        return category_name(self.category)

    def __str__(self) -> str:
        return f"{self.preset_id}: {self.category} x {self.units_per_person_per_day}"
