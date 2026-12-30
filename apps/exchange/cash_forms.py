"""Forms of the pages about cash: the wallet and the bill on the table."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from django import forms
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.common.country_text import local_name, spelled_order
from apps.countries.models import Currency
from apps.exchange.bill import MAX_BILL_PEOPLE, MAX_TIP_PERCENT, ROUND_THE_BILL
from apps.exchange.forms import parse_amount_text, stepper_field

# About a thousand of the largest notes of any currency: enough for people, too little for a mistake.
MAX_WALLET_SUM = Decimal("100000000")


def currency_choices(currencies: Mapping[str, Currency]) -> list[tuple[str, str]]:
    return sorted(
        (
            # The code first: a narrow field cuts the end of the line.
            (code, f"{code} \u00b7 {capfirst(local_name(currency.name))}")
            for code, currency in currencies.items()
        ),
        key=lambda choice: spelled_order(choice[1].partition("\u00b7")[2]),
    )


class WalletForm(forms.Form):
    """Whose notes to look at, in which money to read them, and perhaps a sum to make up."""

    there = forms.ChoiceField(label=gettext_lazy("Their money"))
    home = forms.ChoiceField(label=gettext_lazy("Your money"))
    sum = forms.CharField(label=gettext_lazy("Sum to pay"), required=False, max_length=24)

    def __init__(self, *args, currencies: Mapping[str, Currency], **kwargs):
        super().__init__(*args, **kwargs)
        self._currencies = currencies
        choices = currency_choices(currencies)
        for name in ("there", "home"):
            self.fields[name].choices = choices
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        self.fields["sum"].widget.attrs.update(
            {
                "class": "qa-text-input",
                "inputmode": "decimal",
                "autocomplete": "off",
                "placeholder": gettext_lazy("optional"),
            }
        )

    def clean(self):
        cleaned = super().clean()
        currency = self._currencies.get(cleaned.get("there", ""))
        text = (cleaned.get("sum") or "").strip()
        cleaned["amount"] = None
        if currency is None or not text:
            return cleaned
        try:
            amount = parse_amount_text(text, minor_units=currency.minor_units)
        except forms.ValidationError as error:
            self.add_error("sum", error)
            return cleaned
        if amount > MAX_WALLET_SUM:
            self.add_error("sum", _("This sum does not fit in a wallet. Try a smaller one."))
        elif amount > 0:
            cleaned["amount"] = amount
        return cleaned


class BillForm(forms.Form):
    """A bill in a restaurant: where, how much, how many people and what to add."""

    country = forms.ChoiceField(label=gettext_lazy("Country"))
    home = forms.ChoiceField(label=gettext_lazy("Your money"))
    amount = forms.CharField(label=gettext_lazy("The bill"), max_length=24)
    people = stepper_field(gettext_lazy("People"), low=1, high=MAX_BILL_PEOPLE, required=True)
    tip = forms.CharField(max_length=4)

    def __init__(
        self,
        *args,
        currencies: Mapping[str, Currency],
        there: Mapping[str, Currency],
        countries: list[tuple[str, str]],
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self._there = there
        self.fields["country"].choices = countries
        self.fields["home"].choices = currency_choices(currencies)
        for name in ("country", "home"):
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        self.fields["amount"].error_messages["required"] = _("Enter the sum on the bill.")
        self.fields["amount"].widget.attrs.update(
            {"class": "qa-text-input", "inputmode": "decimal", "autocomplete": "off"}
        )

    def clean_tip(self) -> Decimal | str:
        text = self.cleaned_data["tip"].strip()
        if text == ROUND_THE_BILL:
            return text
        try:
            percent = Decimal(text)
        except InvalidOperation as error:
            raise forms.ValidationError(_("Choose a tip from the list.")) from error
        if not percent.is_finite() or not 0 <= percent <= MAX_TIP_PERCENT:
            raise forms.ValidationError(_("Choose a tip from the list."))
        return percent

    def clean(self):
        cleaned = super().clean()
        currency = self._there.get(cleaned.get("country", ""))
        if currency is None or not cleaned.get("amount"):
            return cleaned
        try:
            amount = parse_amount_text(cleaned["amount"], minor_units=currency.minor_units)
        except forms.ValidationError as error:
            self.add_error("amount", error)
            return cleaned
        if amount <= 0:
            self.add_error("amount", _("Enter the sum on the bill."))
        elif amount > MAX_WALLET_SUM:
            self.add_error("amount", _("This is a very large bill. Check the sum."))
        else:
            cleaned["sum"] = amount
        return cleaned
