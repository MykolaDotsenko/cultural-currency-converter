from __future__ import annotations

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.accounts.models import AnswerDetail, PreferredLanguage, TravelStyle
from apps.common.country_text import local_name
from apps.countries.models import Currency

User = get_user_model()

# One sentence for the validators in AUTH_PASSWORD_VALIDATORS.
PASSWORD_HINT = gettext_lazy(
    "At least 8 characters. Not a common password, not only numbers and not close to your username."
)


class QuietAuthenticationForm(AuthenticationForm):
    def __init__(self, request=None, *args, **kwargs):
        super().__init__(*args, request=request, **kwargs)
        self.fields["username"].widget.attrs.pop("autofocus", None)
        self.fields["username"].widget.attrs.update(
            {"class": "qa-text-input", "autocomplete": "username"}
        )
        self.fields["password"].widget.attrs.update(
            {"class": "qa-text-input", "autocomplete": "current-password"}
        )


class QuietPasswordChangeForm(PasswordChangeForm):
    """Authenticated password rotation using Django's standard validators."""

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "qa-text-input"
        self.fields["old_password"].label = _("Current password")
        self.fields["new_password1"].help_text = PASSWORD_HINT
        self.fields["new_password2"].label = _("Repeat new password")
        self.fields["new_password2"].help_text = ""
        self.fields["old_password"].widget.attrs.pop("autofocus", None)
        self.fields["old_password"].widget.attrs["autocomplete"] = "current-password"
        self.fields["new_password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["new_password2"].widget.attrs["autocomplete"] = "new-password"


class SignUpForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.pop("autofocus", None)
        self.fields["username"].widget.attrs.update(
            {"class": "qa-text-input", "autocomplete": "username"}
        )
        self.fields["username"].help_text = _("Letters, digits and @ . + - _ only.")
        self.fields["password1"].help_text = PASSWORD_HINT
        self.fields["password2"].label = _("Repeat password")
        self.fields["password2"].help_text = ""
        self.fields["password1"].widget.attrs.update(
            {"class": "qa-text-input", "autocomplete": "new-password"}
        )
        self.fields["password2"].widget.attrs.update(
            {"class": "qa-text-input", "autocomplete": "new-password"}
        )


class ForgottenPasswordRequestForm(forms.Form):
    email = forms.EmailField(
        max_length=254,
        label=gettext_lazy("Verified recovery email"),
        widget=forms.EmailInput(attrs={"class": "qa-text-input", "autocomplete": "email"}),
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class RecoveryEmailEnrollmentForm(forms.Form):
    email = forms.EmailField(
        max_length=254,
        label=gettext_lazy("Recovery email"),
        widget=forms.EmailInput(attrs={"class": "qa-text-input", "autocomplete": "email"}),
    )
    current_password = forms.CharField(
        strip=False,
        label=gettext_lazy("Current password"),
        widget=forms.PasswordInput(
            attrs={"class": "qa-text-input", "autocomplete": "current-password"}
        ),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean_current_password(self):
        value = self.cleaned_data["current_password"]
        if not self.user.check_password(value):
            raise forms.ValidationError(_("Current password is incorrect."))
        return value


class HomeCurrencyPreferenceForm(forms.Form):
    home_currency = forms.ChoiceField(
        required=False,
        label=gettext_lazy("Home currency"),
    )

    def __init__(self, *args, current_code: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        currencies = list(Currency.objects.filter(is_active=True).order_by("code"))
        self._currency_by_code = {currency.code: currency for currency in currencies}
        self.fields["home_currency"].choices = [("", _("No saved default"))] + [
            (currency.code, f"{local_name(currency.name)} · {currency.code}")
            for currency in currencies
        ]
        self.fields["home_currency"].widget.attrs["class"] = "qa-native-select"
        if not self.is_bound and current_code in self._currency_by_code:
            self.initial["home_currency"] = current_code

    def clean_home_currency(self):
        code = str(self.cleaned_data["home_currency"] or "").upper().strip()
        if code and code not in self._currency_by_code:
            raise forms.ValidationError(_("Choose an active currency."))
        return code


class ExplanationPreferencesForm(forms.Form):
    preferred_language = forms.ChoiceField(
        choices=PreferredLanguage.choices,
        label=gettext_lazy("AI explanation language"),
        widget=forms.Select(attrs={"class": "qa-native-select"}),
    )
    answer_detail = forms.ChoiceField(
        choices=AnswerDetail.choices,
        label=gettext_lazy("Answer detail"),
        widget=forms.Select(attrs={"class": "qa-native-select"}),
    )
    travel_style = forms.ChoiceField(
        choices=TravelStyle.choices,
        label=gettext_lazy("Travel emphasis"),
        widget=forms.Select(attrs={"class": "qa-native-select"}),
    )


class PaymentFeeProfileNameForm(forms.Form):
    profile_name = forms.CharField(
        max_length=80,
        label=gettext_lazy("Profile name"),
        widget=forms.TextInput(
            attrs={
                "class": "qa-text-input",
                "autocomplete": "off",
                "placeholder": gettext_lazy("e.g. Travel card"),
            }
        ),
    )

    def clean_profile_name(self):
        return " ".join(self.cleaned_data["profile_name"].split())


class BudgetPresetNameForm(forms.Form):
    preset_name = forms.CharField(
        max_length=80,
        label=gettext_lazy("Preset name"),
        widget=forms.TextInput(
            attrs={
                "class": "qa-text-input",
                "autocomplete": "off",
                "placeholder": gettext_lazy("e.g. Weekend city"),
            }
        ),
    )

    def clean_preset_name(self):
        return " ".join(self.cleaned_data["preset_name"].split())


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label=gettext_lazy("Current password"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "qa-text-input", "autocomplete": "current-password"}
        ),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError(_("The password is incorrect."))
        return password
