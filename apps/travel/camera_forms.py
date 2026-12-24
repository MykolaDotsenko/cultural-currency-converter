from __future__ import annotations

from decimal import Decimal
from typing import Any

from django import forms
from django.utils.translation import gettext as _

from apps.exchange.camera import (
    CameraTokenError,
    load_camera_candidate_token,
)
from apps.exchange.forms import parse_amount_text
from apps.travel.camera_scope import camera_scope_for_scenario


class CameraCandidateConfirmationForm(forms.Form):
    candidate_token = forms.CharField(widget=forms.HiddenInput())
    amount = forms.CharField(
        max_length=64,
        widget=forms.TextInput(
            attrs={
                "class": "qa-text-input",
                "inputmode": "decimal",
                "autocomplete": "off",
            }
        ),
    )

    def __init__(
        self,
        *args: Any,
        scenario_id: int,
        destination_currency_code: str,
        destination_minor_units: int,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.scope = camera_scope_for_scenario(scenario_id)
        self.destination_currency_code = destination_currency_code.upper()
        self.destination_minor_units = destination_minor_units
        self.fields["amount"].label = _("Amount in %(destination_currency_code)s") % {
            "destination_currency_code": self.destination_currency_code
        }

    def add_error(self, field: str | None, error: Any) -> None:
        super().add_error(field, error)
        if field == "amount":
            self.fields["amount"].widget.attrs.update(
                {
                    "aria-invalid": "true",
                    "aria-describedby": "camera_amount-error",
                }
            )

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        token = cleaned.get("candidate_token")
        if not token:
            return cleaned

        try:
            snapshot = load_camera_candidate_token(
                str(token),
                expected_scope=self.scope,
            )
        except CameraTokenError as exc:
            raise forms.ValidationError(str(exc)) from exc

        if snapshot.currency_code and snapshot.currency_code != self.destination_currency_code:
            raise forms.ValidationError(
                _(
                    "The image appears to use %(currency_code)s, but this saved trip uses %(destination_currency_code)s. Scan a matching price or add the spend manually."
                )
                % {
                    "currency_code": snapshot.currency_code,
                    "destination_currency_code": self.destination_currency_code,
                }
            )

        raw = cleaned.get("amount")
        if raw is None or self.has_error("amount"):
            return cleaned
        try:
            amount = parse_amount_text(
                str(raw),
                minor_units=self.destination_minor_units,
            )
        except forms.ValidationError as exc:
            self.add_error("amount", exc)
            return cleaned

        if amount <= Decimal("0"):
            self.add_error("amount", _("Enter an amount greater than zero."))
            return cleaned

        cleaned["candidate_snapshot"] = snapshot
        cleaned["confirmed_amount"] = amount
        return cleaned


class CameraConfirmedSpendForm(forms.Form):
    """Explicit signed handoff from Camera confirmation to saved-trip spend."""

    confirmed_camera_token = forms.CharField(
        max_length=2048,
        widget=forms.HiddenInput(),
    )
