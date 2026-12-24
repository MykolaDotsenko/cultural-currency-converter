from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from apps.accounts.ai_preferences import explanation_preferences
from apps.accounts.auth_throttle import (
    AuthThrottleUnavailable,
    note_signup_attempt,
    signup_allowed,
)
from apps.accounts.forms import (
    DeleteAccountForm,
    ExplanationPreferencesForm,
    HomeCurrencyPreferenceForm,
    RecoveryEmailEnrollmentForm,
    SignUpForm,
)
from apps.accounts.models import VerifiedRecoveryEmail
from apps.accounts.preferences import (
    home_currency_code,
    recent_history_enabled,
    set_explanation_preferences,
    set_home_currency,
    set_recent_history_enabled,
)
from apps.exchange.budget_presets import (
    budget_presets_for_user,
    delete_budget_preset,
)
from apps.exchange.fee_profiles import (
    delete_payment_fee_profile,
    payment_fee_profiles_for_user,
)


def _safe_next(request: HttpRequest) -> str:
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if not candidate:
        return ""
    allowed = {request.get_host()}
    return (
        candidate
        if url_has_allowed_host_and_scheme(
            candidate,
            allowed_hosts=allowed,
            require_https=request.is_secure(),
        )
        else ""
    )


@require_http_methods(["GET", "POST"])
def signup(request: HttpRequest) -> HttpResponse:
    next_url = _safe_next(request)
    recovery = {"email_recovery_enabled": settings.ACCOUNT_EMAIL_VERIFICATION_ENABLED}
    if request.user.is_authenticated:
        return redirect(next_url or reverse("profile"))

    if request.method == "POST":
        remote_address = request.META.get("REMOTE_ADDR", "")
        try:
            if not signup_allowed(remote_addr=remote_address):
                response = render(
                    request,
                    "accounts/signup.html",
                    {
                        "form": SignUpForm(),
                        **recovery,
                        "next": next_url,
                        "auth_guard_error": _("Too many sign-up attempts. Please try again later."),
                    },
                    status=429,
                )
                response["Cache-Control"] = "no-store"
                response["Retry-After"] = "900"
                return response
            note_signup_attempt(remote_addr=remote_address)
        except AuthThrottleUnavailable:
            response = render(
                request,
                "accounts/signup.html",
                {
                    "form": SignUpForm(),
                    **recovery,
                    "next": next_url,
                    "auth_guard_error": _(
                        "Sign-up is temporarily unavailable. Please try again later."
                    ),
                },
                status=503,
            )
            response["Cache-Control"] = "no-store"
            return response

    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(
            request,
            _("Your account is ready. What you save now is on every device you sign in to."),
        )
        return redirect(next_url or reverse("saved_state"))

    return render(
        request,
        "accounts/signup.html",
        {"form": form, "next": next_url, **recovery},
    )


def _profile_context(
    user,
    *,
    home_currency_form: HomeCurrencyPreferenceForm | None = None,
    home_currency: str | None = None,
    explanation_form: ExplanationPreferencesForm | None = None,
    recovery_email_form: RecoveryEmailEnrollmentForm | None = None,
) -> dict[str, object]:
    current_home_currency = home_currency if home_currency is not None else home_currency_code(user)
    ai_preferences = explanation_preferences(user)
    return {
        "recent_history_enabled": recent_history_enabled(user),
        "home_currency_form": home_currency_form
        or HomeCurrencyPreferenceForm(current_code=current_home_currency),
        "home_currency_code": current_home_currency,
        "explanation_preferences_form": explanation_form
        or ExplanationPreferencesForm(
            initial={
                "preferred_language": ai_preferences.locale,
                "answer_detail": ai_preferences.answer_detail,
                "travel_style": ai_preferences.travel_style,
            }
        ),
        "payment_fee_profiles": payment_fee_profiles_for_user(user),
        "budget_presets": budget_presets_for_user(user),
        "recovery_email_enabled": settings.ACCOUNT_EMAIL_VERIFICATION_ENABLED,
        "recovery_email_identity": VerifiedRecoveryEmail.objects.filter(user=user).first(),
        "recovery_email_form": recovery_email_form or RecoveryEmailEnrollmentForm(user=user),
    }


@login_required
@require_http_methods(["GET"])
def profile(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "accounts/profile.html",
        _profile_context(request.user),
    )


@login_required
@require_http_methods(["POST"])
def update_home_currency_preference(request: HttpRequest) -> HttpResponse:
    current_code = home_currency_code(request.user)
    form = HomeCurrencyPreferenceForm(
        request.POST,
        current_code=current_code,
    )
    if not form.is_valid():
        messages.error(request, "Home currency preference was not changed.")
        return render(
            request,
            "accounts/profile.html",
            _profile_context(
                request.user,
                home_currency_form=form,
                home_currency=current_code,
            ),
            status=422,
        )

    code = form.cleaned_data["home_currency"]
    set_home_currency(request.user, currency_code=code)
    if code:
        messages.success(request, _("%(code)s is now your default home currency.") % {"code": code})
    else:
        messages.success(request, _("Saved home currency default was cleared."))
    return redirect("profile")


@login_required
@require_http_methods(["POST"])
def update_explanation_preferences(request: HttpRequest) -> HttpResponse:
    form = ExplanationPreferencesForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Explanation preferences were not changed.")
        return render(
            request,
            "accounts/profile.html",
            _profile_context(request.user, explanation_form=form),
            status=422,
        )

    set_explanation_preferences(
        request.user,
        preferred_language=form.cleaned_data["preferred_language"],
        answer_detail=form.cleaned_data["answer_detail"],
        travel_style=form.cleaned_data["travel_style"],
    )
    messages.success(
        request,
        _("Explanation preferences saved. They affect optional AI presentation only."),
    )
    return redirect("profile")


@login_required
@require_http_methods(["POST"])
def update_recent_history_preference(request: HttpRequest) -> HttpResponse:
    action = request.POST.get("action", "")
    if action not in {"enable", "disable"}:
        messages.error(request, "Recent-history preference was not changed.")
        return redirect("profile")

    enabled = action == "enable"
    set_recent_history_enabled(request.user, enabled=enabled)
    if enabled:
        messages.success(
            request,
            _("Cross-device recent history is on. Only future successful conversions are stored."),
        )
    else:
        messages.success(
            request,
            _("Cross-device recent history is off. Existing account history was kept."),
        )
    return redirect("profile")


@login_required
@require_http_methods(["POST"])
def delete_budget_preset_view(request: HttpRequest, preset_id: int) -> HttpResponse:
    if delete_budget_preset(request.user, preset_id=preset_id):
        messages.success(request, _("Budget preset deleted."))
    else:
        messages.info(request, "That budget preset is no longer available.")
    return redirect("profile")


@login_required
@require_http_methods(["POST"])
def delete_fee_profile(request: HttpRequest, profile_id: int) -> HttpResponse:
    if delete_payment_fee_profile(request.user, profile_id=profile_id):
        messages.success(request, _("Payment fee profile deleted."))
    else:
        messages.info(request, "That payment fee profile is no longer available.")
    return redirect("profile")


@login_required
@require_http_methods(["GET", "POST"])
def delete_account(request: HttpRequest) -> HttpResponse:
    form = DeleteAccountForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        user = request.user
        logout(request)
        user.delete()
        messages.success(request, _("Your account and account-owned saved data were deleted."))
        return redirect("converter")

    return render(request, "accounts/delete_account.html", {"form": form})
