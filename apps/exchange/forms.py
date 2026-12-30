from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django import forms
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from apps.common.country_text import local_name, local_order, place_label, spelled_order
from apps.common.device_time import last_day_with_a_rate
from apps.common.language import page_language
from apps.countries.currency_list import OFTEN_CHOSEN
from apps.countries.models import City, Country, CountryCurrency, Currency
from apps.culture.models import TypicalPriceCategory
from apps.exchange.ask import MAX_QUESTION_LENGTH
from apps.exchange.budget import (
    BudgetAssumptions,
    BudgetBasis,
    BudgetCategoryAssumption,
    BudgetInterpretationError,
)
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateSeriesRangeError, normalize_currency_code
from apps.exchange.enough import MAX_DAYS, MAX_PEOPLE
from apps.exchange.further import ORDERED_ITEMS
from apps.exchange.moments import Moment, MomentChoices, years_before
from apps.exchange.payment_estimate import MAX_FX_MARKUP_PERCENT
from apps.exchange.price_check import CHECK_ITEMS, MAX_COVERED
from apps.exchange.quick_phrase import PhraseCurrency, PhrasePlace
from apps.exchange.shopping import (
    MAX_SHOPPING_FX_MARKUP_PERCENT,
    ShoppingAssumptions,
    ShoppingCalculationError,
)
from apps.exchange.usual_day import DAY_ITEMS, MAX_COUNT, MAX_PLACES, DayItem, UsualDay

MAX_CONVERSION_AMOUNT = Decimal("1000000000")
RATE_MODE_LATEST = "latest"
RATE_MODE_HISTORICAL = "historical"
RATE_MODE_CHOICES = (
    (RATE_MODE_LATEST, gettext_lazy("Today")),
    (RATE_MODE_HISTORICAL, gettext_lazy("Historical rate")),
)
_AMOUNT_PATTERN = re.compile(r"^\d+(?:[.,]\d+)?$")
_API_PADDED_DECIMAL_PATTERN = re.compile(r"^\d{1,3}\.\d{2}0$")
# "17 450" is unambiguous: a space can only separate thousands, never a fraction.
_SPACE_GROUPED_PATTERN = re.compile(r"^\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?$")

# "1,234.56", "1.234,56" and "1,000,000" can be read in one way only, "1,500" cannot.
_GROUPED_PATTERN = re.compile(
    r"^\d{1,3}(?:(?:,\d{3})+\.\d+|(?:\.\d{3})+,\d+|(?:,\d{3}){2,}|(?:\.\d{3}){2,})$"
)


def parse_amount_text(value: str, *, minor_units: int) -> Decimal:
    """Parse a user-facing amount without guessing grouping semantics."""

    text = value.strip()
    if not text:
        raise forms.ValidationError(_("Enter an amount."))
    if text.startswith("-"):
        raise forms.ValidationError(_("Enter zero or a positive amount."))
    if _SPACE_GROUPED_PATTERN.fullmatch(text):
        text = re.sub(r"[ \u00a0\u202f]", "", text)
    elif _GROUPED_PATTERN.fullmatch(text):
        first = re.search(r"[.,]", text)
        text = text.replace(first[0] if first else "", "")
    if not _AMOUNT_PATTERN.fullmatch(text):
        raise forms.ValidationError(_("Enter an amount such as 1234.56 or 1 234,56."))

    separator = "," if "," in text else "." if "." in text else None
    fraction = text.split(separator, 1)[1] if separator else ""
    integer = text.split(separator, 1)[0] if separator else text
    significant_fraction = fraction.rstrip("0")

    if (
        separator
        and len(fraction) == 3
        and len(integer) <= 3
        # "1,500" may mean fifteen hundred, so trailing zeros do not make it a safe decimal.
        and int(integer) > 0
        and minor_units != 3
    ):
        raise forms.ValidationError(
            _("This amount is ambiguous. Enter it without thousands separators.")
        )
    if significant_fraction and minor_units == 0:
        raise forms.ValidationError(_("This money has no cents. Enter a whole sum."))
    if len(significant_fraction) > minor_units:
        raise forms.ValidationError(
            ngettext(
                "This currency supports at most %(count)s decimal place.",
                "This currency supports at most %(count)s decimal places.",
                minor_units,
            )
            % {"count": minor_units}
        )

    try:
        amount = Decimal(text.replace(",", "."))
    except InvalidOperation as exc:
        raise forms.ValidationError(_("Enter a valid decimal amount.")) from exc

    if amount > MAX_CONVERSION_AMOUNT:
        raise forms.ValidationError(_("Enter an amount no greater than 1,000,000,000."))
    return amount


def api_decimal_text(value: str) -> str:
    """Drop one redundant zero from a machine decimal such as ``12.500``.

    A person typing ``1.500`` may mean fifteen hundred, so web input rejects it. API v1 defines a
    dot as the decimal separator and has always accepted that padding.
    """

    text = value.strip()
    return text[:-1] if _API_PADDED_DECIMAL_PATTERN.fullmatch(text) else value


DestinationResolution = tuple[Country, City | None, Currency]


def _destination_reference_choices() -> tuple[
    dict[str, Currency],
    dict[str, DestinationResolution],
    list[tuple[str, str]],
    list[object],
]:
    currencies = list(Currency.objects.with_guide().order_by("code"))
    currency_by_code = {currency.code: currency for currency in currencies}
    currency_choices = [
        (currency.code, f"{local_name(currency.name)} · {currency.code}") for currency in currencies
    ]

    primary_links = list(
        CountryCurrency.objects.current()
        .primary()
        .select_related("country", "currency")
        .order_by("country__name", "country__iso2")
    )
    destination_by_token: dict[str, DestinationResolution] = {}
    country_choices: list[tuple[str, str]] = []
    country_ids: list[int] = []
    for link in primary_links:
        token = link.country.iso2
        destination_by_token[token] = (link.country, None, link.currency)
        country_choices.append((token, f"{local_name(link.country.name)} · {link.currency.code}"))
        country_ids.append(link.country_id)

    city_choices: list[tuple[str, str]] = []
    if country_ids:
        for city in (
            City.objects.filter(
                is_active=True,
                country_id__in=country_ids,
                country__is_active=True,
            )
            .select_related("country")
            .order_by("country__name", "name", "slug")
        ):
            country_entry = destination_by_token.get(city.country.iso2)
            if country_entry is None:
                continue
            currency = country_entry[2]
            token = f"{city.country.iso2}:{city.slug}"
            destination_by_token[token] = (city.country, city, currency)
            city_choices.append(
                (
                    token,
                    f"{local_name(city.name)}, {local_name(city.country.name)} · {currency.code}",
                )
            )

    destination_choices: list[object] = [("", _("Choose a country or city"))]
    if page_language() != "en":
        # The database sorts by the English name.
        city_choices.sort(key=lambda choice: spelled_order(choice[1]))
        country_choices.sort(key=lambda choice: spelled_order(choice[1]))
    if city_choices:
        destination_choices.append((_("Cities"), city_choices))
    if country_choices:
        destination_choices.append((_("Countries"), country_choices))

    return currency_by_code, destination_by_token, currency_choices, destination_choices


def _city_choices(cities: dict[str, PricedCity]) -> list[tuple[str, str]]:
    """Priced cities, in the order of the page's alphabet."""

    choices = [(token, city.label) for token, city in cities.items()]
    return (
        choices
        if page_language() == "en"
        else sorted(choices, key=lambda choice: spelled_order(choice[1]))
    )


def _place_preview_attrs(target: str) -> dict[str, str]:
    """Show the photograph of a place as soon as it is chosen."""

    return {
        "hx-get": reverse_lazy("place_preview"),
        "hx-target": f"#{target}",
        "hx-trigger": "change",
        "hx-sync": "this:replace",
    }


def destination_reference() -> dict[str, DestinationResolution]:
    """Every place a person may choose, by the value its option carries."""

    return _destination_reference_choices()[1]


def phrase_reference_data() -> tuple[
    tuple[PhraseCurrency, ...], tuple[PhrasePlace, ...], dict[str, int]
]:
    """Describe every currency and place a typed or dictated phrase may name."""

    currencies, destinations, _currency_choices, _destination_choices = (
        _destination_reference_choices()
    )
    return (
        tuple(
            PhraseCurrency(code=currency.code, name=currency.name, symbol=currency.symbol)
            for currency in currencies.values()
        ),
        tuple(
            PhrasePlace(
                country_code=country.iso2,
                name=city.name if city is not None else country.name,
                currency_code=currency.code,
                city_slug=city.slug if city is not None else "",
            )
            for country, city, currency in destinations.values()
        ),
        {currency.code: currency.minor_units for currency in currencies.values()},
    )


def comparison_destination_handoff_supported(country_code: str, city_slug: str = "") -> bool:
    """Share the exact canonical comparison destination registry and readiness rule."""

    _currencies, destinations, _currency_choices, _destination_choices = (
        _destination_reference_choices()
    )
    token = f"{country_code}:{city_slug}" if city_slug else country_code
    return len(destinations) >= 2 and token in destinations


class DestinationModeForm(forms.Form):
    """Destination-first entry point that resolves into the canonical converter."""

    amount = forms.CharField(max_length=64, label=gettext_lazy("Amount"))
    source_currency = forms.ChoiceField(label=gettext_lazy("Your currency"))
    destination = forms.ChoiceField(label=gettext_lazy("Where are you going?"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        (
            self._currency_by_code,
            self._destination_by_token,
            currency_choices,
            destination_choices,
        ) = _destination_reference_choices()
        self.fields["source_currency"].choices = currency_choices
        self.fields["destination"].choices = destination_choices

        self.fields["amount"].widget.attrs.update(
            {
                "class": "qa-text-input",
                "inputmode": "decimal",
                "autocomplete": "off",
                "placeholder": "100",
            }
        )
        self.fields["source_currency"].widget.attrs["class"] = "qa-native-select"
        self.fields["destination"].widget.attrs.update(
            {"class": "qa-native-select", **_place_preview_attrs("destination-preview")}
        )

        if not self.is_bound:
            self.initial.setdefault("amount", "100")
            preferred_source = "EUR" if "EUR" in self._currency_by_code else ""
            if not preferred_source and self._currency_by_code:
                preferred_source = next(iter(self._currency_by_code))
            if preferred_source:
                self.initial.setdefault("source_currency", preferred_source)

    @property
    def reference_data_ready(self) -> bool:
        return bool(self._currency_by_code and self._destination_by_token)

    @property
    def places(self) -> dict[str, DestinationResolution]:
        return self._destination_by_token

    def active_source_currency(self, code: str) -> Currency | None:
        """Resolve only currencies currently accepted by Destination Mode."""
        return self._currency_by_code.get(code.strip().upper())

    def add_error(self, field, error):
        super().add_error(field, error)
        if field and field in self.fields:
            self.fields[field].widget.attrs.update(
                {
                    "aria-invalid": "true",
                    "aria-describedby": f"{field}-error",
                }
            )

    def clean(self):
        cleaned = super().clean()

        source_code = str(cleaned.get("source_currency") or "").upper()
        source_currency = self._currency_by_code.get(source_code)
        raw_amount = cleaned.get("amount")
        if source_currency is not None and raw_amount is not None:
            try:
                cleaned["amount_decimal"] = parse_amount_text(
                    str(raw_amount),
                    minor_units=source_currency.minor_units,
                )
            except forms.ValidationError as exc:
                self.add_error("amount", exc)

        destination_token = str(cleaned.get("destination") or "")
        destination = self._destination_by_token.get(destination_token)
        if destination is not None:
            country, city, currency = destination
            cleaned["destination_country"] = country.iso2
            cleaned["destination_city_slug"] = city.slug if city is not None else ""
            cleaned["destination_currency"] = currency.code

        return cleaned


BY_COUNTRY = "country"
BY_CURRENCY = "currency"
_COUNTRY_FIELDS = ("source_country", "destination_country")


def _grouped_currencies(currencies: list[Currency]) -> list[tuple[str, list[tuple[str, str]]]]:
    """The few that most people ask for, then all the others by name."""

    def choice(currency: Currency) -> tuple[str, str]:
        return currency.code, f"{capfirst(local_name(currency.name))} · {currency.code}"

    by_code = {currency.code: currency for currency in currencies}
    often = [choice(by_code[code]) for code in OFTEN_CHOSEN if code in by_code]
    others = sorted(
        (currency for currency in currencies if currency.code not in OFTEN_CHOSEN),
        key=lambda currency: local_order(currency.name),
    )
    return [
        (_("Often chosen"), often),
        (_("Other currencies"), [choice(currency) for currency in others]),
    ]


class CurrentConversionForm(forms.Form):
    rate_mode = forms.ChoiceField(
        required=False,
        choices=RATE_MODE_CHOICES,
        initial=RATE_MODE_LATEST,
        widget=forms.RadioSelect,
        label=gettext_lazy("Rate date"),
    )
    requested_date = forms.DateField(
        required=False,
        label=gettext_lazy("Which day"),
        widget=forms.HiddenInput(),
    )
    amount = forms.CharField(max_length=64, label=gettext_lazy("Amount"))
    source_country = forms.ChoiceField(required=False, label=gettext_lazy("Source country"))
    source_currency = forms.ChoiceField(label=gettext_lazy("Source currency"))
    destination_country = forms.ChoiceField(
        required=False, label=gettext_lazy("Destination country")
    )
    destination_currency = forms.ChoiceField(label=gettext_lazy("Destination currency"))
    destination_city_slug = forms.CharField(
        required=False,
        max_length=140,
        widget=forms.HiddenInput(),
    )
    # What a person picks on the two plates: countries with their money, or money alone.
    choose = forms.CharField(required=False, max_length=8, widget=forms.HiddenInput())
    # The two countries from before the switch to money alone, for the way back: "DE-JP".
    places = forms.CharField(required=False, max_length=5, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        if args and args[0] is not None and "rate_mode" not in args[0]:
            data = args[0].copy()
            data["rate_mode"] = RATE_MODE_LATEST
            args = (data, *args[1:])
        elif kwargs.get("data") is not None and "rate_mode" not in kwargs["data"]:
            data = kwargs["data"].copy()
            data["rate_mode"] = RATE_MODE_LATEST
            kwargs["data"] = data

        super().__init__(*args, **kwargs)
        self.moment = self._read_moment()
        self.by_currency = self._without_countries()

        raw_mode = (
            self.data.get("rate_mode")
            if self.is_bound
            else self.initial.get("rate_mode", RATE_MODE_LATEST)
        )
        historical_mode = raw_mode == RATE_MODE_HISTORICAL
        currency_query = (
            Currency.objects.all() if historical_mode else Currency.objects.filter(is_active=True)
        )
        currencies = list(currency_query.order_by("code"))

        self._archived_bound_codes: set[str] = set()
        if self.is_bound and not historical_mode:
            raw_codes = {
                str(self.data.get(field_name) or "").upper().strip()
                for field_name in ("source_currency", "destination_currency")
            }
            raw_codes.discard("")
            archived_bound = list(
                Currency.objects.filter(code__in=raw_codes, is_active=False)
                .only("code", "name")
                .order_by("code")
            )
            self._archived_bound_codes = {currency.code for currency in archived_bound}
            currencies.extend(archived_bound)
        countries = list(Country.objects.filter(is_active=True).order_by("name"))

        self._currency_by_code = {currency.code: currency for currency in currencies}
        self._country_by_code = {country.iso2: country for country in countries}

        currency_choices = _grouped_currencies(currencies)
        country_choices = [("", _("Any country"))] + [
            (country.iso2, f"{local_name(country.name)} · {country.iso2}")
            for country in sorted(countries, key=lambda country: local_order(country.name))
        ]

        self.fields["source_currency"].choices = currency_choices
        self.fields["destination_currency"].choices = currency_choices
        self.fields["source_country"].choices = country_choices
        self.fields["destination_country"].choices = country_choices

        for field_name in (
            "source_country",
            "source_currency",
            "destination_country",
            "destination_currency",
        ):
            self.fields[field_name].widget.attrs["class"] = "qa-native-select"

    def add_error(self, field, error):
        super().add_error(field, error)
        if field and field in self.fields and field != "amount":
            self.fields[field].widget.attrs.update(
                {
                    "aria-invalid": "true",
                    "aria-describedby": f"{field}-error",
                }
            )

    def _without_countries(self) -> bool:
        """Money alone when it was asked for, and when two currencies came without a country."""

        given = self.data if self.is_bound else self.initial
        countries = [str(given.get(name) or "") for name in _COUNTRY_FIELDS]
        choose = given.get("choose")
        if choose != BY_CURRENCY and (
            choose == BY_COUNTRY
            or any(countries)
            or not (given.get("source_currency") and given.get("destination_currency"))
        ):
            return False
        alone = given.copy()
        alone["choose"] = BY_CURRENCY
        if any(countries):
            alone["places"] = "-".join(countries)[:5]
        for name in (*_COUNTRY_FIELDS, "destination_city_slug"):
            alone[name] = ""
        if self.is_bound:
            self.data = alone
        else:
            self.initial = alone
        return True

    def _read_moment(self) -> Moment | None:
        """The chosen time. Three lists and a date in an old link are two ways to say it."""

        last = last_day_with_a_rate()
        given = self.data if self.is_bound else self.initial
        moment = Moment.read(given, last=last)
        if moment is None:
            try:
                return Moment.of(date.fromisoformat(str(given.get("requested_date") or "")))
            except ValueError:
                return None
        said = given.copy()
        said["requested_date"] = moment.first.isoformat() if moment.is_day else ""
        if self.is_bound:
            self.data = said
        else:
            self.initial = said
        return moment

    @property
    def when(self) -> MomentChoices:
        """The lists of the date. They open one year back, where the answer is not today's."""

        today = timezone.localdate()
        moment = self.moment or Moment.of(years_before(today, 1))
        return MomentChoices(chosen=moment, today=today)

    @property
    def past_period(self) -> bool:
        """A whole month or year is asked for. It has an average and no conversion of its own."""

        return bool(self.historical_mode and self.moment and not self.moment.is_day)

    @property
    def reference_data_ready(self) -> bool:
        return bool(self._currency_by_code)

    def currency_for_code(self, code: str | None) -> Currency | None:
        return self._currency_by_code.get((code or "").upper())

    def country_for_code(self, code: str | None) -> Country | None:
        return self._country_by_code.get((code or "").upper())

    def clean(self):
        cleaned = super().clean()

        rate_mode = cleaned.get("rate_mode") or RATE_MODE_LATEST
        cleaned["rate_mode"] = rate_mode
        requested_date = cleaned.get("requested_date")
        if rate_mode == RATE_MODE_HISTORICAL:
            if requested_date is None:
                # A whole month or year has its average; only a day can be converted here.
                if not self.past_period:
                    self.add_error("requested_date", _("Choose a historical date."))
            elif requested_date > last_day_with_a_rate():
                self.add_error("requested_date", _("Historical date cannot be in the future."))
        else:
            cleaned["requested_date"] = None

        source_code = cleaned.get("source_currency")
        source_currency = self.currency_for_code(source_code)
        raw_amount = cleaned.get("amount")
        if source_currency is not None and raw_amount is not None:
            try:
                cleaned["amount_decimal"] = parse_amount_text(
                    raw_amount,
                    minor_units=source_currency.minor_units,
                )
            except forms.ValidationError as exc:
                self.add_error("amount", exc)

        if rate_mode == RATE_MODE_LATEST:
            archived_sides: set[str] = set()
            for side in ("source", "destination"):
                raw_code = str(self.data.get(f"{side}_currency") or "").upper().strip()
                if raw_code not in self._archived_bound_codes:
                    continue
                currency = self.currency_for_code(raw_code)
                if currency is not None:
                    archived_sides.add(side)
                    self.add_error(
                        f"{side}_currency",
                        _(
                            "%(name)s (%(code)s) is no longer in use, so it has no rate for "
                            "today. Choose “Historical rate” to use it."
                        )
                        % {"name": local_name(currency.name), "code": currency.code},
                    )
            for side in ("source", "destination"):
                if side not in archived_sides:
                    self._validate_country_currency(side, cleaned)

        self._validate_destination_city(cleaned)
        return cleaned

    @property
    def historical_mode(self) -> bool:
        if self.is_bound:
            return self.data.get("rate_mode") == RATE_MODE_HISTORICAL
        return self.initial.get("rate_mode") == RATE_MODE_HISTORICAL

    def _validate_destination_city(self, cleaned: dict[str, object]) -> None:
        city_slug = str(cleaned.get("destination_city_slug") or "").strip().lower()
        cleaned["destination_city_slug"] = city_slug
        if not city_slug:
            return

        country_code = str(cleaned.get("destination_country") or "").upper()
        if not country_code:
            cleaned["destination_city_slug"] = ""
            self.add_error(
                "destination_country",
                _("Choose the destination country again to keep the selected city context."),
            )
            return

        exists = City.objects.filter(
            country__iso2=country_code,
            country__is_active=True,
            slug=city_slug,
            is_active=True,
        ).exists()
        if not exists:
            cleaned["destination_city_slug"] = ""
            self.add_error(
                "destination_country",
                _(
                    "The selected city is no longer available for this destination. "
                    "Choose the destination again."
                ),
            )

    def _validate_country_currency(self, side: str, cleaned: dict[str, object]) -> None:
        country_code = cleaned.get(f"{side}_country")
        currency_code = cleaned.get(f"{side}_currency")
        if not country_code or not currency_code:
            return

        exists = (
            CountryCurrency.objects.current()
            .filter(
                country__iso2=country_code,
                currency__code=currency_code,
            )
            .exists()
        )
        if not exists:
            self.add_error(
                f"{side}_currency",
                _(
                    "Choose a currency currently associated with this country, "
                    "or remove the country context."
                ),
            )


class PaymentEstimateForm(forms.Form):
    fx_markup_percent = forms.DecimalField(
        required=False,
        min_value=Decimal("0"),
        max_value=MAX_FX_MARKUP_PERCENT,
        max_digits=5,
        decimal_places=2,
        initial=Decimal("0"),
        label=gettext_lazy("Card markup"),
        widget=forms.NumberInput(
            attrs={
                "class": "qa-text-input",
                "inputmode": "decimal",
                "min": "0",
                "max": format(MAX_FX_MARKUP_PERCENT, "f"),
                "step": "0.01",
            }
        ),
    )
    source_fixed_fee = forms.CharField(
        required=False,
        initial="0",
        max_length=64,
        widget=forms.TextInput(
            attrs={
                "class": "qa-text-input",
                "inputmode": "decimal",
                "autocomplete": "off",
            }
        ),
    )
    destination_fixed_fee = forms.CharField(
        required=False,
        initial="0",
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
        *args,
        source_currency_code: str,
        destination_currency_code: str,
        source_minor_units: int,
        destination_minor_units: int,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.source_minor_units = source_minor_units
        self.destination_minor_units = destination_minor_units
        self.fields["source_fixed_fee"].label = _("Fixed fee in %(source_currency_code)s") % {
            "source_currency_code": source_currency_code
        }
        self.fields["destination_fixed_fee"].label = _(
            "Fixed local fee in %(destination_currency_code)s"
        ) % {"destination_currency_code": destination_currency_code}

    def add_error(self, field, error):
        super().add_error(field, error)
        if field and field in self.fields:
            self.fields[field].widget.attrs.update(
                {
                    "aria-invalid": "true",
                    "aria-describedby": f"{field}-error",
                }
            )

    def clean(self):
        cleaned = super().clean()
        self._clean_fee(
            cleaned,
            field_name="source_fixed_fee",
            minor_units=self.source_minor_units,
        )
        self._clean_fee(
            cleaned,
            field_name="destination_fixed_fee",
            minor_units=self.destination_minor_units,
        )
        if cleaned.get("fx_markup_percent") is None and not self.has_error("fx_markup_percent"):
            cleaned["fx_markup_percent"] = Decimal("0")
        return cleaned

    def _clean_fee(
        self,
        cleaned: dict[str, object],
        *,
        field_name: str,
        minor_units: int,
    ) -> None:
        raw = cleaned.get(field_name)
        if raw is None or self.has_error(field_name):
            return
        try:
            parsed = parse_amount_text(str(raw).strip() or "0", minor_units=minor_units)
        except forms.ValidationError as exc:
            self.add_error(field_name, exc)
            return
        cleaned[f"{field_name}_decimal"] = parsed


class ShoppingCalculationForm(forms.Form):
    """Explicit foreign-purchase inputs for the canonical shopping calculation."""

    purchase_country = forms.ChoiceField(required=False, label=gettext_lazy("Where is the shop?"))
    purchase_currency = forms.ChoiceField(label=gettext_lazy("Price is in"))
    home_currency = forms.ChoiceField(label=gettext_lazy("Your currency"))
    item_price = forms.CharField(max_length=64, label=gettext_lazy("Price"))
    shipping = forms.CharField(
        required=False, max_length=64, initial="0", label=gettext_lazy("Shipping")
    )
    known_fees = forms.CharField(
        required=False,
        max_length=64,
        initial="0",
        label=gettext_lazy("Fees you know about"),
    )
    fx_markup_percent = forms.DecimalField(
        required=False,
        min_value=Decimal("0"),
        max_value=MAX_SHOPPING_FX_MARKUP_PERCENT,
        max_digits=5,
        decimal_places=2,
        initial=Decimal("0"),
        label=gettext_lazy("Card or bank markup"),
        widget=forms.NumberInput(
            attrs={
                "class": "qa-text-input",
                "inputmode": "decimal",
                "min": "0",
                "max": format(MAX_SHOPPING_FX_MARKUP_PERCENT, "f"),
                "step": "0.01",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        currencies = list(Currency.objects.with_guide().order_by("code"))
        countries = list(Country.objects.filter(is_active=True).order_by("name"))
        self._currency_by_code = {currency.code: currency for currency in currencies}
        self._country_by_code = {country.iso2: country for country in countries}

        currency_choices = [
            (currency.code, f"{currency.code} · {local_name(currency.name)}")
            for currency in currencies
        ]
        self.fields["purchase_currency"].choices = currency_choices
        self.fields["home_currency"].choices = currency_choices
        self.fields["purchase_country"].choices = [("", _("Choose a country"))] + [
            (country.iso2, local_name(country.name))
            for country in sorted(countries, key=lambda country: local_order(country.name))
        ]

        for field_name in ("purchase_country", "purchase_currency", "home_currency"):
            self.fields[field_name].widget.attrs["class"] = "qa-native-select"
        self.fields["purchase_country"].widget.attrs.update(
            _place_preview_attrs("destination-preview")
        )
        for field_name in ("item_price", "shipping", "known_fees"):
            self.fields[field_name].widget.attrs.update(
                {
                    "class": "qa-text-input",
                    "inputmode": "decimal",
                    "autocomplete": "off",
                }
            )

        if not self.is_bound and currencies:
            home_code = str(self.initial.get("home_currency") or "")
            if home_code not in self._currency_by_code:
                home_code = "EUR" if "EUR" in self._currency_by_code else currencies[0].code
            purchase_code = next(
                (
                    code
                    for code in ("USD", "JPY", "GBP")
                    if code in self._currency_by_code and code != home_code
                ),
                next(
                    (currency.code for currency in currencies if currency.code != home_code),
                    home_code,
                ),
            )
            self.initial.setdefault("home_currency", home_code)
            self.initial.setdefault("purchase_currency", purchase_code)
            self.initial.setdefault("item_price", "100")

    @property
    def reference_data_ready(self) -> bool:
        return len(self._currency_by_code) >= 2

    def add_error(self, field, error):
        super().add_error(field, error)
        if field and field in self.fields:
            self.fields[field].widget.attrs.update(
                {
                    "aria-invalid": "true",
                    "aria-describedby": f"{field}-error",
                }
            )

    def clean(self):
        cleaned = super().clean()
        purchase_code = str(cleaned.get("purchase_currency") or "").upper()
        home_code = str(cleaned.get("home_currency") or "").upper()
        purchase_currency = self._currency_by_code.get(purchase_code)
        home_currency = self._currency_by_code.get(home_code)

        if purchase_code and home_code and purchase_code == home_code:
            self.add_error(
                "home_currency",
                _("Choose a different home currency for a foreign-currency purchase."),
            )

        country_code = str(cleaned.get("purchase_country") or "").upper()
        if country_code and purchase_code:
            current_pair = (
                CountryCurrency.objects.current()
                .filter(country__iso2=country_code, currency__code=purchase_code)
                .exists()
            )
            if not current_pair:
                self.add_error(
                    "purchase_currency",
                    _(
                        "This country uses another currency. Choose its currency, "
                        "or leave the country out."
                    ),
                )

        if purchase_currency is not None:
            for field_name in ("item_price", "shipping", "known_fees"):
                raw = str(cleaned.get(field_name) or "").strip()
                if field_name != "item_price" and not raw:
                    raw = "0"
                if not raw:
                    continue
                try:
                    cleaned[f"{field_name}_decimal"] = parse_amount_text(
                        raw,
                        minor_units=purchase_currency.minor_units,
                    )
                except forms.ValidationError as exc:
                    self.add_error(field_name, exc)

        if self.errors or purchase_currency is None or home_currency is None:
            return cleaned

        try:
            assumptions = ShoppingAssumptions(
                item_price=cleaned["item_price_decimal"],
                shipping=cleaned.get("shipping_decimal", Decimal("0")),
                known_fees=cleaned.get("known_fees_decimal", Decimal("0")),
                fx_markup_percent=cleaned.get("fx_markup_percent") or Decimal("0"),
            )
        except (KeyError, ShoppingCalculationError) as exc:
            raise forms.ValidationError(str(exc)) from exc

        cleaned["shopping_assumptions"] = assumptions
        cleaned["purchase_currency_object"] = purchase_currency
        cleaned["home_currency_object"] = home_currency
        cleaned["purchase_country_object"] = self._country_by_code.get(country_code)
        return cleaned


_BUDGET_DEFAULT_UNITS: dict[str, Decimal] = {
    "coffee": Decimal("1"),
    "casual_meal": Decimal("2"),
    "transit": Decimal("2"),
    "groceries": Decimal("1"),
    "other": Decimal("1"),
}
# Offered but not counted until the person asks: most days have no taxi, and a room is shared.
_BUDGET_OPT_IN = frozenset({"burger", "museum", "taxi", "lodging"})


class BudgetInterpretationForm(forms.Form):
    duration_days = forms.IntegerField(
        min_value=1,
        max_value=365,
        initial=3,
        label=gettext_lazy("Trip duration"),
        widget=forms.NumberInput(
            attrs={
                "class": "qa-text-input",
                "inputmode": "numeric",
                "min": "1",
                "max": "365",
                "step": "1",
                "aria-describedby": "duration_days-hint",
            }
        ),
    )
    travelers = forms.IntegerField(
        min_value=1,
        max_value=20,
        initial=1,
        label=gettext_lazy("Travelers"),
        widget=forms.NumberInput(
            attrs={
                "class": "qa-text-input",
                "inputmode": "numeric",
                "min": "1",
                "max": "20",
                "step": "1",
                "aria-describedby": "travelers-hint",
            }
        ),
    )

    def __init__(
        self,
        *args,
        category_options: tuple[tuple[str, str], ...],
        basis: BudgetBasis = BudgetBasis.REFERENCE_CONVERSION,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        if not isinstance(basis, BudgetBasis):
            raise ValueError("Budget form basis must be a BudgetBasis value.")
        self.budget_basis = basis
        allowed_categories = {value for value, _label in self.category_choices()}
        visible_labels: dict[str, str] = {}
        for category, label in category_options:
            if category not in allowed_categories or not re.fullmatch(r"[a-z0-9_]+", category):
                raise ValueError("Budget category keys must be canonical identifiers.")
            if category in visible_labels:
                raise ValueError("Budget category options must be unique.")
            visible_labels[category] = label
        self.category_options = category_options

        # Define every known category as an optional field, but render only the
        # currently sourced options. This preserves a submitted category as an
        # explicit assumption if its source row disappears between page load
        # and POST; the domain can then return insufficient-data rather than
        # silently shrinking the user's basket.
        for category, generic_label in self.category_choices():
            field_name = self.units_field_name(category)
            label = visible_labels.get(category, generic_label)
            self.fields[field_name] = forms.DecimalField(
                required=False,
                min_value=Decimal("0.01"),
                max_value=Decimal("100"),
                max_digits=5,
                decimal_places=2,
                initial=(
                    _BUDGET_DEFAULT_UNITS.get(category, Decimal("1"))
                    if category in visible_labels and category not in _BUDGET_OPT_IN
                    else None
                ),
                label=(
                    _("Hotel room, how many each night")
                    if category == TypicalPriceCategory.LODGING
                    else _("%(label)s, how many a day") % {"label": label}
                ),
                widget=forms.NumberInput(
                    attrs={
                        "class": "qa-text-input",
                        "inputmode": "decimal",
                        "min": "0.01",
                        "max": "100",
                        "step": "0.01",
                        "aria-describedby": (f"{field_name}-anchor {field_name}-source"),
                    }
                ),
            )

    @staticmethod
    def category_choices() -> tuple[tuple[str, str], ...]:
        return tuple((str(value), str(label)) for value, label in TypicalPriceCategory.choices)

    @staticmethod
    def units_field_name(category: str) -> str:
        return f"units_{category}"

    def add_error(self, field, error):
        super().add_error(field, error)
        if field and field in self.fields:
            widget = self.fields[field].widget
            existing_description = str(widget.attrs.get("aria-describedby", "")).strip()
            descriptions = " ".join(
                item for item in (f"{field}-error", existing_description) if item
            )
            widget.attrs.update(
                {
                    "aria-invalid": "true",
                    "aria-describedby": descriptions,
                }
            )

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned

        categories: list[BudgetCategoryAssumption] = []
        for category, _label in self.category_choices():
            value = cleaned.get(self.units_field_name(category))
            if value is None:
                continue
            categories.append(
                BudgetCategoryAssumption(
                    category=category,
                    units_per_person_per_day=value,
                )
            )

        if not categories:
            raise forms.ValidationError(_("Keep at least one daily reference item."))

        try:
            cleaned["budget_assumptions"] = BudgetAssumptions(
                duration_days=cleaned["duration_days"],
                travelers=cleaned["travelers"],
                categories=tuple(categories),
                basis=self.budget_basis,
            )
        except BudgetInterpretationError as exc:
            raise forms.ValidationError(str(exc)) from exc
        return cleaned


_COMPARISON_CATEGORY_OPTIONS: tuple[tuple[str, str], ...] = (
    (TypicalPriceCategory.COFFEE, gettext_lazy("Coffee")),
    (TypicalPriceCategory.CASUAL_MEAL, gettext_lazy("Casual meal")),
    (TypicalPriceCategory.BURGER, gettext_lazy("Big Mac")),
    (TypicalPriceCategory.TRANSIT, gettext_lazy("Transit")),
)


class SameAmountDestinationsForm(forms.Form):
    """View one explicit source amount across several canonical destination scopes."""

    amount = forms.CharField(max_length=64, label=gettext_lazy("Amount"))
    source_currency = forms.ChoiceField(label=gettext_lazy("Your currency"))
    destinations = forms.MultipleChoiceField(
        label=gettext_lazy("Destinations"),
        widget=forms.CheckboxSelectMultiple,
    )

    MIN_DESTINATIONS = 2
    MAX_DESTINATIONS = 4

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        (
            self._currency_by_code,
            self._destination_by_token,
            currency_choices,
            destination_choices,
        ) = _destination_reference_choices()
        self.fields["source_currency"].choices = currency_choices
        # The empty prompt belongs to a dropdown; as a checkbox it would be a fake destination.
        self.fields["destinations"].choices = [
            choice for choice in destination_choices if choice[0]
        ]

        self.fields["amount"].widget.attrs.update(
            {
                "class": "qa-text-input",
                "inputmode": "decimal",
                "autocomplete": "off",
                "placeholder": "100",
            }
        )
        self.fields["source_currency"].widget.attrs["class"] = "qa-native-select"
        self.fields["destinations"].widget.attrs["class"] = "qa-same-amount__choices"

        if not self.is_bound:
            self.initial.setdefault("amount", "100")
            preferred_source = "EUR" if "EUR" in self._currency_by_code else ""
            if not preferred_source and self._currency_by_code:
                preferred_source = next(iter(self._currency_by_code))
            if preferred_source:
                self.initial.setdefault("source_currency", preferred_source)

            preferred_destinations = tuple(
                token
                for token in ("JP:tokyo", "SG:singapore", "CA:toronto")
                if token in self._destination_by_token
            )
            if len(preferred_destinations) >= self.MIN_DESTINATIONS:
                self.initial.setdefault("destinations", preferred_destinations)

    @cached_property
    def place_groups(self) -> dict[str, list[dict[str, object]]]:
        """The chosen places first, then the cities of each region and the whole countries.

        Forty cities in one list are a wall. A person looks for a part of the world, so every
        region opens on its own and what is already chosen never hides in a closed one.
        """

        tokens = {str(token) for token in self["destinations"].value() or ()}
        chosen: list[dict[str, object]] = []
        countries: list[dict[str, object]] = []
        cities: dict[str, list[dict[str, object]]] = {}
        for token, (country, city, currency) in self._destination_by_token.items():
            place = {
                "token": token,
                "name": city.name if city else country.name,
                "detail": country.name if city else currency.code,
                "chosen": token in tokens,
            }
            if place["chosen"]:
                chosen.append(place)
            elif city:
                region = country.region.strip() or _("Other reviewed destinations")
                cities.setdefault(region, []).append(place)
            else:
                countries.append(place)
        for places in (chosen, countries, *cities.values()):
            places.sort(key=lambda place: local_order(str(place["name"])))
        regions = [{"name": name, "places": places} for name, places in cities.items()]
        regions.sort(key=lambda region: local_order(str(region["name"])))
        return {"chosen": chosen, "regions": regions, "countries": countries}

    @property
    def reference_data_ready(self) -> bool:
        return bool(
            self._currency_by_code and len(self._destination_by_token) >= self.MIN_DESTINATIONS
        )

    def add_error(self, field, error):
        super().add_error(field, error)
        if field and field in self.fields:
            self.fields[field].widget.attrs.update(
                {
                    "aria-invalid": "true",
                    "aria-describedby": f"{field}-error",
                }
            )

    def clean(self):
        cleaned = super().clean()

        source_code = str(cleaned.get("source_currency") or "").upper()
        source_currency = self._currency_by_code.get(source_code)
        raw_amount = cleaned.get("amount")
        if source_currency is not None and raw_amount is not None:
            cleaned["source_minor_units"] = source_currency.minor_units
            try:
                cleaned["amount_decimal"] = parse_amount_text(
                    str(raw_amount),
                    minor_units=source_currency.minor_units,
                )
            except forms.ValidationError as exc:
                self.add_error("amount", exc)

        raw_tokens = tuple(str(token) for token in cleaned.get("destinations") or ())
        if raw_tokens:
            unique_tokens = tuple(dict.fromkeys(raw_tokens))
            if len(unique_tokens) != len(raw_tokens):
                self.add_error("destinations", _("Choose each destination only once."))
            if not self.MIN_DESTINATIONS <= len(unique_tokens) <= self.MAX_DESTINATIONS:
                self.add_error(
                    "destinations",
                    (
                        _(
                            "Choose between %(MIN_DESTINATIONS)s and %(MAX_DESTINATIONS)s destinations."
                        )
                        % {
                            "MIN_DESTINATIONS": self.MIN_DESTINATIONS,
                            "MAX_DESTINATIONS": self.MAX_DESTINATIONS,
                        }
                    ),
                )

            resolved = []
            for token in unique_tokens:
                destination = self._destination_by_token.get(token)
                if destination is None:
                    self.add_error(
                        "destinations", _("One selected destination is no longer available.")
                    )
                    continue
                country, city, currency = destination
                resolved.append(
                    {
                        "token": token,
                        "country_code": country.iso2,
                        "country_name": country.name,
                        "city_slug": city.slug if city is not None else "",
                        "city_name": city.name if city is not None else "",
                        "scope_label": (
                            place_label(city.name, country.name)
                            if city is not None
                            else country.name
                        ),
                        "currency_code": currency.code,
                        "minor_units": currency.minor_units,
                    }
                )
            cleaned["resolved_destinations"] = tuple(resolved)

        return cleaned


class DestinationComparisonForm(BudgetInterpretationForm):
    """Compare one explicit source budget across two current destination scopes."""

    amount = forms.CharField(max_length=64, label=gettext_lazy("Amount"))
    source_currency = forms.ChoiceField(label=gettext_lazy("Your currency"))
    left_destination = forms.ChoiceField(label=gettext_lazy("First place"))
    right_destination = forms.ChoiceField(label=gettext_lazy("Second place"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, category_options=_COMPARISON_CATEGORY_OPTIONS, **kwargs)

        (
            self._currency_by_code,
            self._destination_by_token,
            currency_choices,
            destination_choices,
        ) = _destination_reference_choices()

        self.fields["source_currency"].choices = currency_choices
        self.fields["left_destination"].choices = destination_choices
        self.fields["right_destination"].choices = destination_choices

        labels = dict(_COMPARISON_CATEGORY_OPTIONS)
        for category, _label in TypicalPriceCategory.choices:
            field_name = self.units_field_name(category)
            if category not in labels:
                self.fields.pop(field_name, None)
                continue
            self.fields[field_name].label = labels[category]
            self.fields[field_name].widget.attrs["aria-describedby"] = "comparison-day-hint"
        # A Big Mac is the one price we have in every country, so any two places share a line.
        for category in (TypicalPriceCategory.CASUAL_MEAL, TypicalPriceCategory.BURGER):
            self.fields[self.units_field_name(category)].initial = Decimal("1")

        self.fields["amount"].widget.attrs.update(
            {
                "class": "qa-text-input",
                "inputmode": "decimal",
                "autocomplete": "off",
                "placeholder": "500",
            }
        )
        self.fields["source_currency"].widget.attrs["class"] = "qa-native-select"
        for side in ("left", "right"):
            self.fields[f"{side}_destination"].widget.attrs.update(
                {"class": "qa-native-select", **_place_preview_attrs(f"{side}-preview")}
            )

        self.order_fields(
            [
                "amount",
                "source_currency",
                "left_destination",
                "right_destination",
                "duration_days",
                "travelers",
                *(
                    self.units_field_name(category)
                    for category, _label in _COMPARISON_CATEGORY_OPTIONS
                ),
            ]
        )

        if not self.is_bound:
            self.initial.setdefault("amount", "500")
            preferred_source = "EUR" if "EUR" in self._currency_by_code else ""
            if not preferred_source and self._currency_by_code:
                preferred_source = next(iter(self._currency_by_code))
            if preferred_source:
                self.initial.setdefault("source_currency", preferred_source)

    @property
    def reference_data_ready(self) -> bool:
        return bool(self._currency_by_code and len(self._destination_by_token) >= 2)

    @property
    def places(self) -> dict[str, DestinationResolution]:
        return self._destination_by_token

    @property
    def trip_differs(self) -> bool:
        """Whether the folded part of the form holds anything a person must see."""

        names = ["duration_days", "travelers"]
        names += [self.units_field_name(category) for category in self.comparison_categories]
        if self.is_bound and any(name in self.errors for name in names):
            return True
        for name in names:
            try:
                given = Decimal(str(self[name].value()))
            except InvalidOperation:
                return True
            if given != self.fields[name].initial:
                return True
        return False

    @property
    def comparison_categories(self) -> tuple[str, ...]:
        return tuple(category for category, _label in _COMPARISON_CATEGORY_OPTIONS)

    def clean(self):
        cleaned = super().clean()

        source_code = str(cleaned.get("source_currency") or "").upper()
        source_currency = self._currency_by_code.get(source_code)
        raw_amount = cleaned.get("amount")
        if source_currency is not None and raw_amount is not None:
            cleaned["source_minor_units"] = source_currency.minor_units
            try:
                cleaned["amount_decimal"] = parse_amount_text(
                    str(raw_amount),
                    minor_units=source_currency.minor_units,
                )
            except forms.ValidationError as exc:
                self.add_error("amount", exc)

        for side in ("left", "right"):
            token = str(cleaned.get(f"{side}_destination") or "")
            destination = self._destination_by_token.get(token)
            if destination is None:
                continue
            country, city, currency = destination
            cleaned[f"{side}_destination_country"] = country.iso2
            cleaned[f"{side}_destination_city_slug"] = city.slug if city is not None else ""
            cleaned[f"{side}_destination_currency"] = currency.code
            cleaned[f"{side}_destination_minor_units"] = currency.minor_units
            cleaned[f"{side}_destination_name"] = (
                place_label(city.name, country.name) if city is not None else country.name
            )

        left_token = str(cleaned.get("left_destination") or "")
        right_token = str(cleaned.get("right_destination") or "")
        if left_token and right_token and left_token == right_token:
            self.add_error("right_destination", _("Choose a different place."))

        return cleaned


SERIES_PERIOD_CHOICES = (
    ("1y", "1Y"),
    ("5y", "5Y"),
    ("10y", "10Y"),
    ("custom", gettext_lazy("Custom")),
)


def _subtract_years(value, years: int):
    try:
        return value.replace(year=value.year - years)
    except ValueError:
        return value.replace(year=value.year - years, month=2, day=28)


class HistoricalSeriesForm(forms.Form):
    base = forms.CharField(max_length=3)
    quote = forms.CharField(max_length=3)
    amount = forms.CharField(required=False, max_length=64)
    selected_date = forms.DateField()
    requested_date = forms.DateField(required=False)
    period = forms.ChoiceField(choices=SERIES_PERIOD_CHOICES, initial="1y")
    start_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    end_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        cleaned = super().clean()
        today = last_day_with_a_rate()

        for field_name in ("base", "quote"):
            raw_value = cleaned.get(field_name)
            if not raw_value:
                continue
            try:
                cleaned[field_name] = normalize_currency_code(raw_value)
            except ValueError as exc:
                self.add_error(field_name, str(exc))

        base = cleaned.get("base")
        quote = cleaned.get("quote")

        raw_amount = cleaned.get("amount")
        if base and raw_amount:
            source_currency = Currency.objects.filter(code=base).only("minor_units").first()
            if source_currency is not None:
                try:
                    cleaned["amount_decimal"] = parse_amount_text(
                        raw_amount,
                        minor_units=source_currency.minor_units,
                    )
                except forms.ValidationError:
                    cleaned["comparison_amount_error"] = _(
                        "Then & now comparison is unavailable because the amount is invalid."
                    )
            else:
                cleaned["comparison_amount_error"] = _(
                    "We cannot compare then and now for this currency yet."
                )

        if base and quote and base == quote:
            raise forms.ValidationError(
                _(
                    "Historical trend is not shown for identical currencies because the rate is exactly 1:1."
                )
            )

        selected_date = cleaned.get("selected_date")
        if selected_date and selected_date > today:
            self.add_error("selected_date", _("The chosen date cannot be in the future."))

        requested_date = cleaned.get("requested_date")
        if requested_date:
            if requested_date > today:
                self.add_error("requested_date", _("Requested date cannot be in the future."))
            if selected_date and requested_date < selected_date:
                self.add_error(
                    "requested_date",
                    _("The date you asked for cannot be before the date of the rate."),
                )

        period = cleaned.get("period")
        if selected_date and period in {"1y", "5y", "10y"}:
            years = {"1y": 1, "5y": 5, "10y": 10}[period]
            cleaned["start_date_resolved"] = _subtract_years(selected_date, years)
            cleaned["end_date_resolved"] = selected_date
        elif period == "custom":
            start_date = cleaned.get("start_date")
            end_date = cleaned.get("end_date")
            if start_date is None:
                self.add_error("start_date", _("Choose a custom start date."))
            if end_date is None:
                self.add_error("end_date", _("Choose a custom end date."))
            if start_date and end_date:
                if end_date < start_date:
                    self.add_error("end_date", _("Custom end date cannot precede the start date."))
                if end_date > today:
                    self.add_error("end_date", _("Custom end date cannot be in the future."))
                if selected_date and not start_date <= selected_date <= end_date:
                    self.add_error(
                        "selected_date",
                        _("Your own range must include the date of the rate."),
                    )
                if not self.errors:
                    cleaned["start_date_resolved"] = start_date
                    cleaned["end_date_resolved"] = end_date

        if (
            cleaned.get("start_date_resolved")
            and cleaned.get("end_date_resolved")
            and (cleaned["end_date_resolved"] - cleaned["start_date_resolved"]).days > 10 * 366
        ):
            raise forms.ValidationError(
                str(RateSeriesRangeError(_("Historical trend range cannot exceed 10 years.")))
            )

        return cleaned


class CityPairForm(forms.Form):
    """Where a person lives and which city's prices they want to read."""

    home = forms.ChoiceField(label=gettext_lazy("You think in the money of"))
    there = forms.ChoiceField(label=gettext_lazy("You read prices in"))

    def __init__(self, *args, cities: dict[str, PricedCity], **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.choices = _city_choices(cities)
            field.widget.attrs["class"] = "qa-native-select"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("home") and cleaned.get("home") == cleaned.get("there"):
            self.add_error("there", _("Choose two different cities."))
        return cleaned


def _count_field(item: DayItem) -> forms.IntegerField:
    return stepper_field(item.question, low=0, high=MAX_COUNT, required=False)


def stepper_field(label: str, *, low: int, high: int, required: bool) -> forms.IntegerField:
    return forms.IntegerField(
        label=label,
        required=required,
        min_value=low,
        max_value=high,
        error_messages={
            "required": _("Enter a number."),
            "min_value": _("Use %(low)s or more.") % {"low": low},
            "max_value": _("Use %(high)s or fewer.") % {"high": high},
            "invalid": _("Use a whole number."),
        },
        widget=forms.NumberInput(attrs={"class": "qa-counter__value", "inputmode": "numeric"}),
    )


class UsualDayForm(forms.Form):
    """One ordinary day and the cities it is priced in. Every field has a starting answer."""

    MAX_ALSO = MAX_PLACES - 2

    home = forms.ChoiceField(label=gettext_lazy("You live in"))
    there = forms.ChoiceField(label=gettext_lazy("Price it in"))
    also = forms.MultipleChoiceField(
        label=gettext_lazy("And in"), required=False, widget=forms.CheckboxSelectMultiple
    )

    def __init__(self, *args, cities: dict[str, PricedCity], **kwargs):
        super().__init__(*args, **kwargs)
        choices = _city_choices(cities)
        for name in ("home", "there", "also"):
            self.fields[name].choices = choices
        for name in ("home", "there"):
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        for item in DAY_ITEMS:
            self.fields[item.key] = _count_field(item)

    @property
    def counters(self) -> list[forms.BoundField]:
        return [self[item.key] for item in DAY_ITEMS]

    def clean(self):
        cleaned = super().clean()
        places = [cleaned.get("home"), cleaned.get("there"), *cleaned.get("also", ())]
        if len(cleaned.get("also", ())) > self.MAX_ALSO:
            self.add_error(
                "also", _("Choose up to %(MAX_ALSO)s more cities.") % {"MAX_ALSO": self.MAX_ALSO}
            )
        if cleaned.get("home") and cleaned.get("home") == cleaned.get("there"):
            self.add_error("there", _("Choose a different city from the one you live in."))
        # A city already in the pair is simply not repeated.
        cleaned["places"] = tuple(dict.fromkeys(place for place in places if place))
        counts = {item.key: cleaned.get(item.key) or 0 for item in DAY_ITEMS}
        if not any(name in self.errors for name in counts):
            if any(counts.values()):
                cleaned["day"] = UsualDay(**counts)
            else:
                self.add_error(None, _("Count at least one thing in your day."))
        return cleaned


class EnoughForm(forms.Form):
    """A sum, a stay and one visible day. Every field has a starting answer."""

    amount = forms.CharField(max_length=64, label=gettext_lazy("Your money"))
    currency = forms.ChoiceField(label=gettext_lazy("Currency"))
    there = forms.ChoiceField(label=gettext_lazy("You go to"))
    aside = forms.CharField(
        max_length=64,
        required=False,
        label=gettext_lazy("Set aside for a hotel, flights and shopping"),
    )

    def __init__(self, *args, cities: dict[str, PricedCity], **kwargs):
        super().__init__(*args, **kwargs)
        self._currencies = {
            currency.code: currency for currency in Currency.objects.with_guide().order_by("code")
        }
        self.fields["currency"].choices = [
            # The code first: this narrow field cuts the end of the line.
            (code, f"{code} \u00b7 {capfirst(local_name(currency.name))}")
            for code, currency in self._currencies.items()
        ]
        self.fields["there"].choices = _city_choices(cities)
        for name in ("currency", "there"):
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        for name in ("amount", "aside"):
            self.fields[name].widget.attrs.update(
                {"class": "qa-text-input", "inputmode": "decimal", "autocomplete": "off"}
            )
        self.fields["days"] = stepper_field(_("Days"), low=1, high=MAX_DAYS, required=True)
        self.fields["people"] = stepper_field(_("People"), low=1, high=MAX_PEOPLE, required=True)
        for item in DAY_ITEMS:
            self.fields[item.key] = _count_field(item)

    @staticmethod
    def step_limits() -> dict[str, tuple[int, int]]:
        return {
            "days": (1, MAX_DAYS),
            "people": (1, MAX_PEOPLE),
            **{item.key: (0, MAX_COUNT) for item in DAY_ITEMS},
        }

    @property
    def stay(self) -> list[forms.BoundField]:
        return [self["days"], self["people"]]

    @property
    def counters(self) -> list[forms.BoundField]:
        return [self[item.key] for item in DAY_ITEMS]

    def _money(self, name: str, currency: Currency) -> Decimal | None:
        try:
            return parse_amount_text(self.cleaned_data[name], minor_units=currency.minor_units)
        except forms.ValidationError as exc:
            self.add_error(name, exc)
            return None

    def clean(self):
        cleaned = super().clean()
        currency = self._currencies.get(str(cleaned.get("currency") or ""))
        if currency is not None and "amount" in cleaned:
            cleaned["home_currency"] = currency
            amount = self._money("amount", currency)
            aside = self._money("aside", currency) if cleaned.get("aside") else Decimal(0)
            if amount is not None and not amount:
                self.add_error("amount", _("Enter more than zero."))
            elif amount is not None and aside is not None and aside > amount:
                self.add_error("aside", _("This is more than all your money."))
            cleaned["amount_decimal"], cleaned["aside_decimal"] = amount, aside
        counts = {item.key: cleaned.get(item.key) or 0 for item in DAY_ITEMS}
        if not any(name in self.errors for name in counts):
            if any(counts.values()):
                cleaned["day"] = UsualDay(**counts)
            else:
                self.add_error(None, _("Count at least one thing in the day."))
        return cleaned


class AskForm(forms.Form):
    """One question in the person's own words. Its text is read once and kept nowhere."""

    question = forms.CharField(
        max_length=MAX_QUESTION_LENGTH,
        label=gettext_lazy("Your question"),
        error_messages={
            "required": gettext_lazy("Write a question first."),
            "max_length": gettext_lazy("Keep it under %(MAX_QUESTION_LENGTH)s characters.")
            % {"MAX_QUESTION_LENGTH": MAX_QUESTION_LENGTH},
        },
        widget=forms.TextInput(
            attrs={
                "class": "qa-text-input",
                "autocomplete": "off",
                "enterkeyhint": "go",
                "placeholder": gettext_lazy("Do I need cash in Kyoto?"),
            }
        ),
    )


class FurtherForm(forms.Form):
    """A home, one named thing and, for the first list, a sum. Everything has a starting answer."""

    amount = forms.CharField(
        max_length=64,
        label=gettext_lazy("Your money"),
        error_messages={"required": gettext_lazy("Enter a sum.")},
    )
    home = forms.ChoiceField(label=gettext_lazy("You live in"))
    item = forms.ChoiceField(
        choices=[(item.key, item.name) for item in ORDERED_ITEMS], widget=forms.HiddenInput()
    )

    def __init__(self, *args, cities: dict[str, PricedCity], **kwargs):
        super().__init__(*args, **kwargs)
        self._cities = cities
        self.fields["home"].choices = _city_choices(cities)
        self.fields["home"].widget.attrs["class"] = "qa-native-select"
        if "amount" in self.fields:
            self.fields["amount"].widget.attrs.update(
                {"class": "qa-text-input", "inputmode": "decimal", "autocomplete": "off"}
            )

    def clean(self):
        cleaned = super().clean()
        city = self._cities.get(str(cleaned.get("home") or ""))
        if city is not None and "amount" in cleaned:
            try:
                amount = parse_amount_text(cleaned["amount"], minor_units=city.currency.minor_units)
            except forms.ValidationError as exc:
                self.add_error("amount", exc)
            else:
                cleaned["sum"] = amount
                if not amount:
                    self.add_error("amount", _("Enter more than zero."))
        return cleaned


class WorkingTimeForm(FurtherForm):
    """The same home and thing, without a sum."""

    amount = None


class PriceCheckForm(forms.Form):
    """One price, its place and what it is for. The price itself has no starting answer."""

    amount = forms.CharField(
        max_length=64,
        label=gettext_lazy("The price"),
        error_messages={"required": gettext_lazy("Enter the price.")},
    )
    there = forms.ChoiceField(label=gettext_lazy("Where"))
    count = forms.TypedChoiceField(
        label=gettext_lazy("How many"),
        coerce=int,
        choices=[
            (count, gettext_lazy("One") if count == 1 else str(count))
            for count in range(1, MAX_COVERED + 1)
        ],
    )
    home = forms.ChoiceField(label=gettext_lazy("Your own money"))
    # Chosen last, so a price can be entered first and named afterwards.
    item = forms.ChoiceField(
        required=False,
        label=gettext_lazy("What is it for?"),
        choices=[(item.key, item.name) for item in CHECK_ITEMS],
        widget=forms.HiddenInput(),
    )

    def __init__(self, *args, cities: dict[str, PricedCity], **kwargs):
        super().__init__(*args, **kwargs)
        self._cities = cities
        self.home_currencies = {
            currency.code: currency for currency in Currency.objects.with_guide().order_by("code")
        }
        self.fields["home"].choices = [
            # The code first: this narrow field cuts the end of the line.
            (code, f"{code} \u00b7 {capfirst(local_name(currency.name))}")
            for code, currency in self.home_currencies.items()
        ]
        self.fields["there"].choices = _city_choices(cities)
        for name in ("there", "home", "count"):
            # A choice is answered at once and in place; a typed price waits for its button.
            self.fields[name].widget.attrs.update(
                {
                    "class": "qa-native-select",
                    "hx-get": reverse_lazy("price_check"),
                    "hx-trigger": "change",
                    "hx-include": "closest form",
                    "hx-swap": "outerHTML show:none",
                    "hx-sync": "closest form:replace",
                }
            )
        self.fields["amount"].widget.attrs.update(
            {
                "class": "qa-text-input",
                "inputmode": "decimal",
                "autocomplete": "off",
                "enterkeyhint": "done",
            }
        )

    def clean(self):
        cleaned = super().clean()
        city = self._cities.get(str(cleaned.get("there") or ""))
        if city is not None and "amount" in cleaned:
            try:
                paid = parse_amount_text(cleaned["amount"], minor_units=city.currency.minor_units)
            except forms.ValidationError as exc:
                self.add_error("amount", exc)
            else:
                cleaned["paid"] = paid
                if not paid:
                    self.add_error("amount", _("Enter more than zero."))
        return cleaned
