"""Three short stories about one currency: its name, its beginning and one surprising fact.

The words live in `StoryMoment`, so every story passes the same review states as other history. A
part that has no reviewed story is left out; nothing is written to fill the gap.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy

from apps.countries.models import CountryCurrency, Currency
from apps.culture.models import StoryDatePrecision, StoryMoment, StoryMomentCategory
from apps.culture.provenance import is_valid_provenance_url


class StoryPart(StrEnum):
    SURPRISE = "surprise"
    ORIGIN = "origin"
    BEGINNING = "beginning"


PART_CATEGORIES: dict[StoryPart, StoryMomentCategory] = {
    StoryPart.SURPRISE: StoryMomentCategory.CULTURAL_MONEY_FACT,
    StoryPart.ORIGIN: StoryMomentCategory.NAME_ORIGIN,
    StoryPart.BEGINNING: StoryMomentCategory.CURRENCY_INTRODUCTION,
}
_PART_LABELS = {
    StoryPart.SURPRISE: gettext_lazy("Worth retelling"),
    StoryPart.ORIGIN: gettext_lazy("The name"),
    StoryPart.BEGINNING: gettext_lazy("The beginning"),
}

# How people say it in a sentence: "the story of the yen".
SPOKEN_NAMES: dict[str, str] = {
    "AED": gettext_lazy("UAE dirham"),
    "AUD": gettext_lazy("Australian dollar"),
    "BRL": "real",
    "CAD": gettext_lazy("Canadian dollar"),
    "CHF": gettext_lazy("Swiss franc"),
    "CNY": "yuan",
    "CZK": gettext_lazy("Czech koruna"),
    "DKK": gettext_lazy("Danish krone"),
    "EUR": "euro",
    "FIM": "markka",
    "FRF": gettext_lazy("French franc"),
    "GBP": "pound",
    "IDR": "rupiah",
    "INR": gettext_lazy("Indian rupee"),
    "JPY": "yen",
    "KRW": "won",
    "MXN": gettext_lazy("Mexican peso"),
    "NOK": gettext_lazy("Norwegian krone"),
    "NZD": gettext_lazy("New Zealand dollar"),
    "PLN": "złoty",
    "SEK": gettext_lazy("Swedish krona"),
    "SGD": gettext_lazy("Singapore dollar"),
    "THB": "baht",
    "TRY": gettext_lazy("Turkish lira"),
    "UAH": "hryvnia",
    "USD": gettext_lazy("US dollar"),
    "ZAR": "rand",
}


@dataclass(frozen=True, slots=True)
class StorySource:
    name: str
    url: str


@dataclass(frozen=True, slots=True)
class CurrencyStory:
    part: StoryPart
    label: str
    title: str
    text: str
    # A year to print large. Only the beginning has one.
    year: str
    sources: tuple[StorySource, ...]
    checked: str


@dataclass(frozen=True, slots=True)
class CurrencyStories:
    code: str
    name: str
    stories: tuple[CurrencyStory, ...]

    @property
    def missing(self) -> tuple[StoryPart, ...]:
        present = {story.part for story in self.stories}
        return tuple(part for part in StoryPart if part not in present)

    @property
    def lead(self) -> CurrencyStory | None:
        """The one story to show where there is room for one."""

        return self.stories[0] if self.stories else None

    @property
    def rest(self) -> tuple[CurrencyStory, ...]:
        return self.stories[1:]

    @property
    def url(self) -> str:
        return story_url(self.code)


def spoken_name(code: str, fallback: str = "") -> str:
    return SPOKEN_NAMES.get(code, fallback or code)


def story_url(code: str) -> str:
    return reverse("currency_story", kwargs={"currency_code": code})


def _year(moment: StoryMoment) -> str:
    if moment.start_date is None or moment.date_precision == StoryDatePrecision.ERA:
        return ""
    return str(moment.start_date.year)


def _sources(moment: StoryMoment) -> tuple[StorySource, ...]:
    return tuple(
        StorySource(name, url)
        for name, url in (
            (moment.source_name, moment.source_url),
            (moment.second_source_name, moment.second_source_url),
        )
        if name and is_valid_provenance_url(url)
    )


def _story(part: StoryPart, moment: StoryMoment) -> CurrencyStory:
    return CurrencyStory(
        part=part,
        label=_PART_LABELS[part],
        title=moment.title,
        text=moment.summary,
        year=_year(moment) if part is StoryPart.BEGINNING else "",
        sources=_sources(moment),
        checked=date_format(moment.verified_at, "j M Y") if moment.verified_at else "",
    )


def currency_stories(codes: Iterable[str]) -> dict[str, CurrencyStories]:
    """Published stories for several currencies in two queries. Every code gets an entry."""

    wanted = tuple(dict.fromkeys(codes))
    parts = {category: part for part, category in PART_CATEGORIES.items()}
    found: dict[str, dict[StoryPart, CurrencyStory]] = {code: {} for code in wanted}
    moments = (
        StoryMoment.objects.published()
        .filter(
            category__in=parts,
            currencies__code__in=wanted,
            verified_at__isnull=False,
        )
        .distinct()
        .prefetch_related("currencies")
    )
    for moment in moments:
        part = parts[StoryMomentCategory(moment.category)]
        if not _sources(moment):
            continue
        for currency in moment.currencies.all():
            # The model orders by weight, so the first story of a part wins.
            if currency.code in found:
                found[currency.code].setdefault(part, _story(part, moment))
    return {
        code: CurrencyStories(
            code=code,
            name=spoken_name(code),
            stories=tuple(found[code][part] for part in StoryPart if part in found[code]),
        )
        for code in wanted
    }


@dataclass(frozen=True, slots=True)
class CurrencyPlace:
    iso2: str
    name: str


def places_using(currency: Currency, day: date) -> tuple[CurrencyPlace, ...]:
    """Supported countries where this is the main money; for old money, where it used to be."""

    links = CountryCurrency.objects.primary().filter(currency=currency, country__is_active=True)
    current = links.current(day)
    rows = (current if current.exists() else links).values_list("country__iso2", "country__name")
    return tuple(CurrencyPlace(iso2, name) for iso2, name in rows.order_by("country__name"))


def story_gaps(codes: Iterable[str]) -> dict[str, tuple[StoryPart, ...]]:
    """Which currencies still lack a part. The report command and a test read this."""

    return {code: item.missing for code, item in currency_stories(codes).items() if item.missing}
