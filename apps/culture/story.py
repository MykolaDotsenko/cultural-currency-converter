from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import in_place, local_name, of_place
from apps.common.counts import join_words
from apps.common.data_text import local_text
from apps.culture.currency_stories import (
    CurrencyStories,
    currency_stories,
    spoken_name,
)
from apps.culture.models import StoryDatePrecision, StoryMoment
from apps.culture.provenance import is_valid_provenance_url
from apps.culture.services import currency_era_links, select_story_moments


@dataclass(frozen=True, slots=True)
class StoryRequest:
    source_country: str
    source_currency: str
    destination_country: str
    destination_currency: str
    selected_date: date
    historical: bool


@dataclass(frozen=True, slots=True)
class StorySourceRef:
    label: str
    url: str
    source_kind: str = ""
    external_id: str = ""
    published_label: str = ""
    retrieved_label: str = ""
    verified_label: str = ""


@dataclass(frozen=True, slots=True)
class StoryChapter:
    kind: str
    label: str
    title: str
    body: str
    source_refs: tuple[StorySourceRef, ...]
    temporal_scope: str
    temporal_precision: str
    causal_support: bool
    target_date: date | None
    relevance: int


@dataclass(frozen=True, slots=True)
class StoryComposition:
    chapters: tuple[StoryChapter, ...]
    status: str
    selected_date: date
    historical: bool
    # Destination first: that is the money people are curious about.
    currencies: tuple[CurrencyStories, ...] = ()

    @property
    def told(self) -> tuple[CurrencyStories, ...]:
        """Only the currencies that have something to tell."""

        return tuple(currency for currency in self.currencies if currency.stories)

    @property
    def title(self) -> str:
        names = [
            _("the %(name)s") % {"name": local_name(currency.name)} for currency in self.currencies
        ]
        text = join_words(names) or _("the money")
        return text[0].upper() + text[1:]

    @property
    def timeline(self) -> tuple[StoryChapter, ...]:
        """Dated changes of money, oldest first. An undated record has no place in time."""

        dated = [chapter for chapter in self.chapters if chapter.target_date is not None]
        return tuple(sorted(dated, key=lambda chapter: chapter.target_date or date.min))

    @property
    def currency_era_chapters(self) -> tuple[StoryChapter, ...]:
        return tuple(chapter for chapter in self.chapters if chapter.kind.endswith("_currency_era"))

    @property
    def previous_currency_chapters(self) -> tuple[StoryChapter, ...]:
        return tuple(
            chapter for chapter in self.chapters if chapter.kind.endswith("_previous_currency")
        )

    @property
    def historical_moment_chapters(self) -> tuple[StoryChapter, ...]:
        return tuple(chapter for chapter in self.chapters if chapter.kind == "historical_moment")


def compose_story(request: StoryRequest) -> StoryComposition:
    country_codes = tuple(
        code for code in (request.source_country, request.destination_country) if code
    )
    currency_codes = tuple(
        code for code in (request.source_currency, request.destination_currency) if code
    )

    era_links = currency_era_links(
        country_codes=country_codes,
        currency_codes=currency_codes,
        selected_date=request.selected_date,
    )
    moments = select_story_moments(
        country_codes=country_codes,
        currency_codes=currency_codes,
        selected_date=request.selected_date,
        historical=request.historical,
    )

    chapters: list[StoryChapter] = []
    side_pairs = (
        ("source", request.source_country, request.source_currency),
        ("destination", request.destination_country, request.destination_currency),
    )
    for side, country_code, currency_code in side_pairs:
        if not country_code or not currency_code:
            continue
        link = next(
            (
                candidate
                for candidate in era_links
                if candidate.country.iso2 == country_code
                and candidate.currency.code == currency_code
                and _link_applies_on(candidate, request.selected_date)
            ),
            None,
        )
        if link is None:
            continue
        chapters.append(_currency_era_chapter(link, side=side))

        if not request.historical:
            previous_link = _previous_primary_currency_link(
                era_links,
                country_code=country_code,
                current_link=link,
            )
            if previous_link is not None:
                chapters.append(
                    _previous_currency_chapter(
                        previous_link,
                        side=side,
                        current_currency_code=currency_code,
                    )
                )

    for moment in moments:
        chapters.append(_moment_chapter(moment))

    stories = tuple(
        currency_stories(
            code for code in (request.destination_currency, request.source_currency) if code
        ).values()
    )
    told = sum(len(currency.stories) for currency in stories)
    if not chapters and not told:
        status = "unavailable"
    elif len(chapters) + told == 1:
        status = "partial"
    else:
        status = "full"

    return StoryComposition(
        chapters=tuple(chapters),
        status=status,
        selected_date=request.selected_date,
        historical=request.historical,
        currencies=stories,
    )


def _link_applies_on(link, selected_date: date) -> bool:
    return (link.valid_from is None or link.valid_from <= selected_date) and (
        link.valid_to is None or link.valid_to >= selected_date
    )


def _previous_primary_currency_link(
    links: tuple,
    *,
    country_code: str,
    current_link,
):
    if not current_link.is_primary or current_link.valid_from is None:
        return None

    candidates = tuple(
        link
        for link in links
        if link.country.iso2 == country_code
        and link.is_primary
        and link.currency.code != current_link.currency.code
        and link.valid_to is not None
        and link.valid_to < current_link.valid_from
    )
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda link: (
            link.valid_to or date.min,
            link.valid_from or date.min,
        ),
    )


def _previous_currency_chapter(
    link,
    *,
    side: str,
    current_currency_code: str,
) -> StoryChapter:
    date_text = _range_text(link.valid_from, link.valid_to)
    body = _("People %(country_in_sentence)s paid with it%(date_text)s.") % {
        "country_in_sentence": in_place(link.country.name),
        "date_text": date_text,
    }
    source_refs: tuple[StorySourceRef, ...] = ()
    if is_valid_provenance_url(link.source):
        source_refs = (StorySourceRef(label=_("Source of the date"), url=link.source),)

    return StoryChapter(
        kind=f"{side}_previous_currency",
        label=_("Previous currency"),
        title=_("Before the %(spoken_name)s: %(name)s")
        % {
            "spoken_name": local_name(spoken_name(current_currency_code)),
            "name": local_name(link.currency.name),
        },
        body=body,
        source_refs=source_refs,
        temporal_scope=_temporal_scope(link.valid_from, link.valid_to),
        temporal_precision=_("Canonical currency period"),
        causal_support=False,
        target_date=link.valid_to or link.valid_from,
        relevance=95,
    )


def _currency_era_chapter(link, *, side: str) -> StoryChapter:
    date_text = _range_text(link.valid_from, link.valid_to)
    body = _("The %(spoken_name)s has been the money of %(country_in_sentence)s%(date_text)s.") % {
        "spoken_name": local_name(spoken_name(link.currency.code, link.currency.name)),
        "country_in_sentence": of_place(link.country.name),
        "date_text": date_text,
    }
    source_refs: tuple[StorySourceRef, ...] = ()
    if is_valid_provenance_url(link.source):
        source_refs = (StorySourceRef(label=_("Source of the date"), url=link.source),)

    return StoryChapter(
        kind=f"{side}_currency_era",
        label=_("%(title)s currency era") % {"title": side.title()},
        title=f"{local_name(link.country.name)}: {local_name(link.currency.name)}",
        body=body,
        source_refs=source_refs,
        temporal_scope=_temporal_scope(link.valid_from, link.valid_to),
        temporal_precision=_("Canonical currency period"),
        causal_support=False,
        target_date=link.valid_from,
        relevance=100,
    )


def _moment_chapter(moment: StoryMoment) -> StoryChapter:
    return StoryChapter(
        kind="historical_moment",
        label=_("Sourced money history"),
        title=local_text(moment.title),
        body=local_text(moment.summary),
        source_refs=(
            StorySourceRef(
                label=moment.source_name,
                url=moment.source_url,
                source_kind=moment.get_source_kind_display(),
                external_id=moment.external_id,
                published_label=(
                    date_format(moment.source_published_at, "SHORT_DATE_FORMAT")
                    if moment.source_published_at is not None
                    else ""
                ),
                retrieved_label=(
                    date_format(moment.source_retrieved_at, "SHORT_DATE_FORMAT")
                    if moment.source_retrieved_at is not None
                    else ""
                ),
                verified_label=(
                    date_format(moment.verified_at, "SHORT_DATE_FORMAT")
                    if moment.verified_at is not None
                    else ""
                ),
            ),
        ),
        temporal_scope=_temporal_scope(
            moment.start_date,
            moment.end_date,
            precision=moment.date_precision,
        ),
        temporal_precision=_precision_label(moment.date_precision),
        causal_support=moment.supports_causality,
        target_date=moment.start_date or moment.end_date,
        relevance=moment.relevance_weight,
    )


def _range_text(start: date | None, end: date | None) -> str:
    if start and end:
        if start == end:
            return _(" on %(date_format)s") % {
                "date_format": date_format(start, "SHORT_DATE_FORMAT")
            }
        return _(" from %(date_format)s until %(date_format_2)s") % {
            "date_format": date_format(start, "j E Y"),
            "date_format_2": date_format(end, "j E Y"),
        }
    if start:
        return _(" since %(date_format)s") % {"date_format": date_format(start, "j E Y")}
    if end:
        return _(" until %(date_format)s") % {"date_format": date_format(end, "j E Y")}
    return ""


def _precision_label(precision: str) -> str:
    labels = {
        StoryDatePrecision.EXACT_DAY: _("Exact day"),
        StoryDatePrecision.MONTH: _("Month precision"),
        StoryDatePrecision.YEAR: _("Year precision"),
        StoryDatePrecision.RANGE: _("Reviewed range"),
        StoryDatePrecision.ERA: _("Reviewed era"),
        StoryDatePrecision.UNKNOWN: _("Precision not specified"),
    }
    return labels.get(precision, "Precision not specified")


def _format_temporal_date(value: date, *, precision: str) -> str:
    if precision == StoryDatePrecision.YEAR:
        return str(value.year)
    if precision == StoryDatePrecision.MONTH:
        return date_format(value, "F Y")
    if precision == StoryDatePrecision.ERA:
        return str(value.year)
    return date_format(value, "SHORT_DATE_FORMAT")


def _temporal_scope(
    start: date | None,
    end: date | None,
    *,
    precision: str = StoryDatePrecision.EXACT_DAY,
) -> str:
    if start and end:
        start_text = _format_temporal_date(start, precision=precision)
        end_text = _format_temporal_date(end, precision=precision)
        return start_text if start == end else f"{start_text} – {end_text}"
    if start:
        return _("%(format_temporal_date)s onward") % {
            "format_temporal_date": _format_temporal_date(start, precision=precision)
        }
    if end:
        return _("through %(format_temporal_date)s") % {
            "format_temporal_date": _format_temporal_date(end, precision=precision)
        }
    return _("undated sourced context")
