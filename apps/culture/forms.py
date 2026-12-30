from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django import forms
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, pgettext_lazy

from apps.common.country_text import local_name, spelled_order
from apps.common.device_time import last_day_with_a_rate
from apps.countries.models import Country, Currency
from apps.culture.atlas import FIRST_YEAR, RECENT_YEAR
from apps.culture.explore_ai import available_explore_explanation_intents
from apps.culture.family_sum import MAX_STORY, MAX_WHOSE, clean_words
from apps.culture.life_in_money import birth_years
from apps.culture.money_history import MONEY_COUNTRIES, load_money_history
from apps.culture.rate_history import RATE_COUNTRIES, money_named, price_years
from apps.culture.rates_through_time import VIEW_BOTH, VIEW_PLACES, VIEW_TIMES, VIEWS
from apps.culture.story import StoryRequest
from apps.culture.time_machine import DIRECTION_NOW, DIRECTION_THEN, year_range
from apps.exchange.forms import parse_amount_text


def _money_country_choices() -> list[tuple[str, str]]:
    return sorted(
        ((code, local_name(country.name)) for code, country in MONEY_COUNTRIES.items()),
        key=lambda choice: spelled_order(choice[1]),
    )


class ExploreExplanationForm(forms.Form):
    destination_token = forms.ChoiceField(label=gettext_lazy("Reviewed destination"))
    prompt_id = forms.ChoiceField(
        choices=tuple(
            (spec.intent.value, spec.label) for spec in available_explore_explanation_intents()
        )
    )

    def __init__(
        self,
        *args,
        destination_choices: tuple[tuple[str, str], ...],
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.fields["destination_token"].choices = destination_choices
        self.fields["destination_token"].widget.attrs["class"] = "qa-native-select"


class StoryRequestForm(forms.Form):
    source_country = forms.CharField(required=False, max_length=2)
    source_currency = forms.CharField(required=False, max_length=3)
    destination_country = forms.CharField(required=False, max_length=2)
    destination_currency = forms.CharField(required=False, max_length=3)
    selected_date = forms.DateField()
    historical = forms.ChoiceField(
        choices=(("0", gettext_lazy("Current")), ("1", gettext_lazy("Historical")))
    )

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned

        for field_name in ("source_country", "destination_country"):
            code = str(cleaned.get(field_name) or "").upper()
            cleaned[field_name] = code
            if code and not Country.objects.filter(iso2=code).exists():
                self.add_error(field_name, _("Unknown country code."))

        for field_name in ("source_currency", "destination_currency"):
            code = str(cleaned.get(field_name) or "").upper()
            cleaned[field_name] = code
            if code and not Currency.objects.filter(code=code).exists():
                self.add_error(field_name, _("Unknown currency code."))

        if cleaned["selected_date"] > last_day_with_a_rate():
            self.add_error("selected_date", _("Story date cannot be in the future."))

        if cleaned.get("historical") == "0":
            cleaned["selected_date"] = timezone.localdate()

        if not any(
            cleaned.get(field)
            for field in (
                "source_country",
                "source_currency",
                "destination_country",
                "destination_currency",
            )
        ):
            raise forms.ValidationError(_("Story context requires a country or currency."))

        return cleaned

    def to_story_request(self) -> StoryRequest:
        if not self.is_valid():
            raise ValueError("StoryRequestForm must be valid before conversion.")
        return StoryRequest(
            source_country=self.cleaned_data["source_country"],
            source_currency=self.cleaned_data["source_currency"],
            destination_country=self.cleaned_data["destination_country"],
            destination_currency=self.cleaned_data["destination_currency"],
            selected_date=self.cleaned_data["selected_date"],
            historical=self.cleaned_data["historical"] == "1",
        )


class CurrentDestinationContextForm(forms.Form):
    country = forms.CharField(max_length=2)
    currency = forms.CharField(max_length=3)
    amount = forms.DecimalField(
        min_value=Decimal("0"),
        max_digits=40,
        decimal_places=12,
    )

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned

        country_code = str(cleaned.get("country") or "").upper()
        currency_code = str(cleaned.get("currency") or "").upper()
        cleaned["country"] = country_code
        cleaned["currency"] = currency_code

        if not Country.objects.filter(iso2=country_code, is_active=True).exists():
            self.add_error("country", _("Unknown or inactive destination country."))
        if not Currency.objects.filter(code=currency_code).exists():
            self.add_error("currency", _("Unknown destination currency."))

        return cleaned


class TimeMachineForm(forms.Form):
    """One trip through time. Every field has a plain default, so a shared link stays readable."""

    country = forms.ChoiceField(label=gettext_lazy("Country"))
    year = forms.IntegerField(
        label=gettext_lazy("Year"),
        error_messages={
            "required": gettext_lazy("Enter a year."),
            "invalid": gettext_lazy("Enter a year such as 1972."),
        },
    )
    amount = forms.CharField(
        label=gettext_lazy("Amount"),
        max_length=24,
        error_messages={"required": gettext_lazy("Enter an amount.")},
    )
    direction = forms.ChoiceField(
        label=pgettext_lazy("year or today", "Money of"),
        choices=(
            (DIRECTION_THEN, pgettext_lazy("money of", "that year")),
            (DIRECTION_NOW, pgettext_lazy("money of", "today")),
        ),
        required=False,
    )
    to = forms.ChoiceField(label=gettext_lazy("Then take it to"), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = _money_country_choices()
        self.fields["country"].choices = choices
        # Rates are recorded against the US dollar, so the United States has no row of its own.
        rates = {"US", *load_money_history().exchange_rates}
        if "to" in self.fields:
            self.fields["to"].choices = [
                ("", _("Choose for me")),
                *((code, name) for code, name in choices if code in rates),
            ]
        for name in {"country", "direction", "to"} & self.fields.keys():
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        for name in ("year", "amount"):
            self.fields[name].widget.attrs["class"] = "qa-text-input"
        self.fields["year"].widget.attrs.update(
            {"min": min(year_range(code)[0] for code in MONEY_COUNTRIES), "inputmode": "numeric"}
        )
        self.fields["amount"].widget.attrs.update({"inputmode": "decimal", "autocomplete": "off"})

    # The same question for the closest year with prices, when the asked one has none.
    nearest_year = 0

    @property
    def nearest_query(self) -> str:
        """The address that asks for ``nearest_year``. Empty when the year is not the trouble."""

        if not self.nearest_year or set(self.errors) != {"year"}:
            return ""
        asked = {name: self.data.get(name, "") for name in self.fields if name in self.data}
        return urlencode(asked | {"year": self.nearest_year})

    @property
    def more_chosen(self) -> str:
        """What the closed part of the form holds, so nobody has to open it to know."""

        way = (
            _("From today to that year")
            if self["direction"].value() == DIRECTION_NOW
            else _("From that year to today")
        )
        country = MONEY_COUNTRIES.get(self["to"].value() or "")
        return f"{way}, {local_name(country.name)}" if country else str(way)

    def clean_direction(self) -> str:
        return self.cleaned_data["direction"] or DIRECTION_THEN

    def clean(self):
        cleaned = super().clean()
        country = MONEY_COUNTRIES.get(cleaned.get("country", ""))
        year = cleaned.get("year")
        if country is None or year is None:
            return cleaned
        first, last = year_range(country.iso2)
        if not first <= year <= last:
            self.nearest_year = max(first, min(year, last))
            self.add_error(
                "year",
                _("For %(name)s, choose a year from %(first)s to %(last)s.")
                % {"name": local_name(country.name), "first": first, "last": last},
            )
            year = self.nearest_year
        if "amount" in cleaned:
            era = (
                country.current_era
                if cleaned.get("direction") == DIRECTION_NOW
                else country.era(year)
            )
            try:
                amount = parse_amount_text(cleaned["amount"], minor_units=era.minor_units)
            except forms.ValidationError as exc:
                self.add_error("amount", exc)
            else:
                if amount <= 0:
                    self.add_error("amount", _("Enter an amount above zero."))
                cleaned["amount"] = amount
        return cleaned


class FamilySumForm(TimeMachineForm):
    """The sum itself. It may appear in an address; the words never do."""

    direction = None
    to = None

    field_order = ("country", "year", "amount")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["amount"].label = _("Amount, in the money of that year")


class FamilyWordsForm(FamilySumForm):
    """The sum with the words someone has chosen to share."""

    whose = forms.CharField(
        label=gettext_lazy("Whose money was it?"), max_length=MAX_WHOSE, required=False
    )
    story = forms.CharField(
        label=gettext_lazy("What was it for?"), max_length=MAX_STORY, required=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("whose", "story"):
            self.fields[name].widget.attrs.update({"class": "qa-text-input", "autocomplete": "off"})

    def clean_whose(self) -> str:
        return clean_words(self.cleaned_data["whose"], MAX_WHOSE)

    def clean_story(self) -> str:
        return clean_words(self.cleaned_data["story"], MAX_STORY)


class TripInYearForm(forms.Form):
    """Home, destination and today's budget. A missing or odd year falls back to a good one."""

    home = forms.ChoiceField(
        label=gettext_lazy("You live in"),
        error_messages={"required": gettext_lazy("Choose your country.")},
    )
    there = forms.ChoiceField(
        label=gettext_lazy("You go to"),
        error_messages={"required": gettext_lazy("Choose a country.")},
    )
    amount = forms.CharField(
        label=gettext_lazy("Your budget today"),
        max_length=24,
        error_messages={"required": gettext_lazy("Enter an amount.")},
    )
    year = forms.IntegerField(
        label=gettext_lazy("Year"),
        required=False,
        error_messages={"invalid": gettext_lazy("Enter a year such as 1985.")},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = _money_country_choices()
        for name in ("home", "there"):
            self.fields[name].choices = [("", _("Choose a country")), *choices]
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        for name, mode in (("amount", "decimal"), ("year", "numeric")):
            self.fields[name].widget.attrs.update(
                {"class": "qa-text-input", "inputmode": mode, "autocomplete": "off"}
            )

    # Short names keep the address readable: ?from=FI&to=JP.
    def add_prefix(self, field_name: str) -> str:
        return {"home": "from", "there": "to"}.get(field_name, field_name)

    def clean(self):
        cleaned = super().clean()
        home = MONEY_COUNTRIES.get(cleaned.get("home", ""))
        if home is not None and home.iso2 == cleaned.get("there"):
            self.add_error("there", _("Choose two different countries."))
        if home is not None and "amount" in cleaned:
            try:
                amount = parse_amount_text(
                    cleaned["amount"], minor_units=home.current_era.minor_units
                )
            except forms.ValidationError as exc:
                self.add_error("amount", exc)
            else:
                if amount <= 0:
                    self.add_error("amount", _("Enter an amount above zero."))
                cleaned["amount"] = amount
        return cleaned


class LifeInMoneyForm(forms.Form):
    """Where and when somebody was born, and the same for a second person if there is one."""

    country = forms.ChoiceField(
        label=gettext_lazy("Country of childhood"),
        error_messages={"required": gettext_lazy("Choose a country.")},
    )
    born = forms.IntegerField(
        label=gettext_lazy("Year of birth"),
        error_messages={
            "required": gettext_lazy("Enter a year such as 1985."),
            "invalid": gettext_lazy("Enter a year such as 1985."),
        },
    )
    other = forms.ChoiceField(label=gettext_lazy("Country of the other person"), required=False)
    other_born = forms.IntegerField(
        label=gettext_lazy("Year of birth of the other person"),
        required=False,
        error_messages={"invalid": gettext_lazy("Enter a year such as 1985.")},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = _money_country_choices()
        self.fields["country"].choices = choices
        self.fields["other"].choices = [("", _("Nobody")), *choices]
        for name in ("country", "other"):
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        for name in ("born", "other_born"):
            self.fields[name].widget.attrs.update(
                {"class": "qa-text-input", "inputmode": "numeric", "autocomplete": "off"}
            )

    @property
    def asks_for_two(self) -> bool:
        return bool(self.data.get("other") or self.data.get("other_born"))

    def _check_year(self, cleaned: dict, country_name: str, year_name: str) -> None:
        code, born = cleaned.get(country_name), cleaned.get(year_name)
        if not code or born is None:
            return
        first, last = birth_years(code)
        if not first <= born <= last:
            self.add_error(
                year_name,
                _("Choose a year from %(first)s to %(last)s.") % {"first": first, "last": last},
            )

    def clean(self):
        cleaned = super().clean()
        self._check_year(cleaned, "country", "born")
        self._check_year(cleaned, "other", "other_born")
        # Half an answer about the second person is a question, not a reason to drop them.
        if cleaned.get("other") and "other_born" in cleaned and cleaned["other_born"] is None:
            self.add_error("other_born", _("Enter a year such as 1985."))
        if cleaned.get("other_born") and not cleaned.get("other") and "other" not in self.errors:
            self.add_error("other", _("Choose a country."))
        return cleaned


class MoneyAtlasForm(forms.Form):
    """Whose money to follow over the map, and in which year."""

    home = forms.ChoiceField(label=gettext_lazy("Money from"))
    year = forms.IntegerField(
        label=gettext_lazy("Year"),
        min_value=FIRST_YEAR,
        max_value=RECENT_YEAR - 1,
        error_messages={"invalid": gettext_lazy("Enter a year such as 1985.")},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["home"].choices = _money_country_choices()
        self.fields["home"].widget.attrs["class"] = "qa-native-select"


class RatesThroughTimeForm(forms.Form):
    """One sum, two countries and one or two years. Years outside the record are never an error."""

    view = forms.CharField(required=False, max_length=8, widget=forms.HiddenInput)
    home = forms.ChoiceField()
    there = forms.ChoiceField()
    amount = forms.CharField(
        label=gettext_lazy("Amount"),
        max_length=24,
        error_messages={"required": gettext_lazy("Enter an amount.")},
    )
    year = forms.CharField(required=False, max_length=8)
    later = forms.CharField(required=False, max_length=8)
    money = forms.CharField(required=False, max_length=9)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        view = self.data.get("view") if self.data else ""
        self.view_name = view if view in VIEWS else VIEW_PLACES
        choices = sorted(
            ((code, local_name(country.name)) for code, country in RATE_COUNTRIES.items()),
            key=lambda choice: spelled_order(choice[1]),
        )
        priced = [choice for choice in choices if price_years(choice[0]) is not None]
        for name, options in (
            ("home", choices),
            ("there", priced if self.view_name == VIEW_BOTH else choices),
        ):
            self.fields[name].choices = options
            self.fields[name].widget.attrs["class"] = "qa-native-select"
        times = self.view_name == VIEW_TIMES
        self.fields["home"].label = _("Money of") if times else _("From")
        self.fields["there"].label = _("What it cost in") if times else _("To")
        self.fields["amount"].widget.attrs.update(
            {"class": "qa-text-input", "inputmode": "decimal", "autocomplete": "off"}
        )

    # Short names keep the address readable: ?from=US&to=JP.
    def add_prefix(self, field_name: str) -> str:
        return {"home": "from", "there": "to"}.get(field_name, field_name)

    def _year(self, name: str, fallback: int) -> int:
        text = self.cleaned_data.get(name) or ""
        return int(text) if text.isascii() and text.isdigit() else fallback

    def clean_view(self) -> str:
        return self.view_name

    def clean(self):
        cleaned = super().clean()
        home = RATE_COUNTRIES.get(cleaned.get("home", ""))
        if home is not None and home.iso2 == cleaned.get("there"):
            self.add_error("there", _("Choose two different countries."))
        cleaned["year"] = self._year("year", 1985)
        cleaned["later"] = self._year("later", 0)
        if home is None or "amount" not in cleaned:
            return cleaned
        money = money_named(home, cleaned.get("money") or "")
        cleaned["money"] = money.code if money else ""
        try:
            # Old money and small sums alike: two decimals are enough for every currency here.
            amount = parse_amount_text(cleaned["amount"], minor_units=2)
        except forms.ValidationError as exc:
            self.add_error("amount", exc)
        else:
            if amount <= 0:
                self.add_error("amount", _("Enter an amount above zero."))
            cleaned["amount"] = amount
        return cleaned
