from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date

from django.db.models import Q
from django.utils.text import capfirst

from apps.common.country_text import local_name, spelled_order
from apps.common.language import page_language
from apps.countries.currency_list import OFTEN_CHOSEN, currency_places
from apps.countries.models import CountryCurrency, Currency


@dataclass(frozen=True, slots=True)
class CurrencySearchOption:
    country_code: str
    country_name: str
    currency_code: str
    currency_name: str
    country_context: bool
    primary: bool
    historical: bool


def _text_rank(value: str, query: str) -> int:
    normalized = value.casefold()
    if normalized == query:
        return 0
    if normalized.startswith(query):
        return 1
    if query in normalized:
        return 2
    return 3


def _option_rank(
    option: CurrencySearchOption,
    *,
    query: str,
    preferred_country_code: str,
    preferred_currency_code: str,
) -> tuple[int, int, str, str]:
    if query:
        if (not option.country_context and option.currency_code.casefold() == query) or (
            option.country_context
            and (option.country_code.casefold() == query or option.country_name.casefold() == query)
        ):
            match_rank = 0
        elif option.country_context and option.country_name.casefold().startswith(query):
            # "Ukr" asks for the country, whose name also begins the name of its money.
            match_rank = 1
        else:
            match_rank = (
                min(
                    _text_rank(option.currency_code, query),
                    _text_rank(option.currency_name, query),
                    _text_rank(option.country_code, query) if option.country_context else 3,
                    _text_rank(option.country_name, query) if option.country_context else 3,
                )
                + 2
            )
        context_rank = 1 if option.country_context else 0
        return (
            match_rank,
            context_rank,
            spelled_order(option.country_name),
            option.currency_code,
        )

    preferred_pair = (
        option.country_context
        and option.country_code == preferred_country_code
        and option.currency_code == preferred_currency_code
    )
    preferred_currency = (
        not option.country_context and option.currency_code == preferred_currency_code
    )
    if preferred_pair:
        relevance_rank = 0
    elif preferred_currency:
        relevance_rank = 1
    elif option.country_context and option.primary:
        relevance_rank = 2
    elif option.country_context:
        relevance_rank = 3
    else:
        relevance_rank = 4

    return (
        relevance_rank,
        1 if option.historical else 0,
        spelled_order(option.country_name),
        option.currency_code,
    )


def search_currency_options(
    *,
    query: str,
    historical_mode: bool,
    selected_date: date | None = None,
    preferred_country_code: str = "",
    preferred_currency_code: str = "",
    limit: int = 20,
) -> tuple[CurrencySearchOption, ...]:
    """Search local country/currency reference data for the web picker.

    The query is deliberately request-independent and never reaches an external provider.
    """

    if limit <= 0:
        return ()

    normalized_query = " ".join(query.split())[:80]
    query_key = normalized_query.casefold()
    preferred_country = preferred_country_code.upper().strip()
    preferred_currency = preferred_currency_code.upper().strip()

    currency_qs = (
        Currency.objects.all() if historical_mode else Currency.objects.filter(is_active=True)
    )
    if historical_mode and selected_date is not None:
        link_qs = CountryCurrency.objects.on_date(selected_date)
    elif historical_mode:
        link_qs = CountryCurrency.objects.all()
    else:
        link_qs = CountryCurrency.objects.current()

    translated = page_language() != "en"
    if normalized_query and not translated:
        currency_qs = currency_qs.filter(
            Q(code__icontains=normalized_query) | Q(name__icontains=normalized_query)
        )
        link_qs = link_qs.filter(
            Q(country__iso2__icontains=normalized_query)
            | Q(country__name__icontains=normalized_query)
            | Q(currency__code__icontains=normalized_query)
            | Q(currency__name__icontains=normalized_query)
        )

    currency_rows = currency_qs.only("code", "name", "is_active").order_by("code")
    link_rows = (
        link_qs.select_related("country", "currency")
        .only(
            "country__iso2",
            "country__name",
            "currency__code",
            "currency__name",
            "currency__is_active",
            "is_primary",
            "valid_to",
        )
        .order_by("country__name", "-is_primary", "currency__code")
    )

    candidates: list[CurrencySearchOption] = [
        CurrencySearchOption(
            country_code="",
            country_name="",
            currency_code=currency.code,
            currency_name=local_name(currency.name),
            country_context=False,
            primary=False,
            historical=not currency.is_active,
        )
        for currency in currency_rows
    ]

    english: dict[tuple[str, str], tuple[str, ...]] = {
        ("", currency.code): (currency.name,) for currency in currency_rows
    }
    seen_pairs: set[tuple[str, str]] = set()
    for link in link_rows:
        identity = (link.country.iso2, link.currency.code)
        if identity in seen_pairs:
            continue
        seen_pairs.add(identity)
        english[identity] = (link.country.name, link.currency.name)
        candidates.append(
            CurrencySearchOption(
                country_code=link.country.iso2,
                country_name=local_name(link.country.name),
                currency_code=link.currency.code,
                currency_name=local_name(link.currency.name),
                country_context=True,
                primary=link.is_primary,
                historical=historical_mode
                and (not link.currency.is_active or link.valid_to is not None),
            )
        )

    if normalized_query and translated:
        # The database knows only English names, so names in another language are compared here.
        candidates = [
            option
            for option in candidates
            if any(
                query_key in text.casefold()
                for text in (
                    option.currency_code,
                    option.currency_name,
                    option.country_code,
                    option.country_name,
                    *english.get(
                        (option.country_code, option.currency_code),
                        (),
                    ),
                )
            )
        ]

    candidates.sort(
        key=lambda option: _option_rank(
            option,
            query=query_key,
            preferred_country_code=preferred_country,
            preferred_currency_code=preferred_currency,
        )
    )
    if not normalized_query or len(candidates) >= limit:
        return tuple(candidates[:limit])
    # "Hungary" has no guide here, but its money has a rate. It comes after everything we know more.
    known = {option.currency_code for option in candidates}
    by_place = search_money(query=normalized_query, past=historical_mode).others
    return (
        *candidates,
        *(
            CurrencySearchOption(
                country_code="",
                country_name="",
                currency_code=money.code,
                currency_name=money.name,
                country_context=False,
                primary=False,
                historical=not money.in_use,
            )
            for money in by_place
            if money.code not in known
        ),
    )[:limit]


@dataclass(frozen=True, slots=True)
class MoneyOption:
    code: str
    name: str
    in_use: bool
    # The country that answered the search, when it was not the currency itself.
    place: str = ""


@dataclass(frozen=True, slots=True)
class MoneyList:
    """The money to choose from. Without a search it comes in groups, each currency once."""

    recent: tuple[MoneyOption, ...] = ()
    often: tuple[MoneyOption, ...] = ()
    others: tuple[MoneyOption, ...] = ()


def _word_rank(text: str, query: str) -> int:
    """0 for the word itself, 1 for its beginning, 2 for the beginning of a later word."""

    folded = text.casefold()
    if folded == query:
        return 0
    if folded.startswith(query):
        return 1
    if f" {query}" in folded or f"-{query}" in folded:
        return 2
    return 3 if query in folded else 9


def search_money(*, query: str, past: bool, recent: Sequence[str] = ()) -> MoneyList:
    """Currencies alone, found by name, by code or by a country that uses them.

    A past day also offers the money our countries gave up.
    """

    offered = Q(is_active=True) | Q(country_links__isnull=False) if past else Q(is_active=True)
    rows = Currency.objects.filter(offered).distinct().only("code", "name", "is_active")
    by_code = {
        row.code: MoneyOption(row.code, capfirst(local_name(row.name)), row.is_active)
        for row in rows
    }
    in_order = sorted(by_code.values(), key=lambda option: spelled_order(option.name))

    wanted = " ".join(query.split())[:80].casefold()
    if not wanted:
        newest = [code for code in recent if code in by_code]
        often = [code for code in OFTEN_CHOSEN if code in by_code and code not in newest]
        return MoneyList(
            recent=tuple(by_code[code] for code in newest),
            often=tuple(by_code[code] for code in often),
            others=tuple(option for option in in_order if option.code not in {*newest, *often}),
        )

    english = {row.code: row.name for row in rows}
    languages = tuple(dict.fromkeys((page_language(), "en")))
    found: list[tuple[int, int, MoneyOption]] = []
    popular = {code: place - len(OFTEN_CHOSEN) for place, code in enumerate(OFTEN_CHOSEN)}
    for by_name, option in enumerate(in_order):
        place_in_order = popular.get(option.code, by_name)
        names = (option.code, option.name, english[option.code])
        rank = min(_word_rank(text, wanted) for text in names)
        places = [
            name
            for language in languages
            for name in currency_places(language).get(option.code, ())
        ]
        nearest = min(places, key=lambda name: _word_rank(name, wanted), default="")
        place_rank = _word_rank(nearest, wanted) if nearest else 9
        # "Iran" is a question about a country, although "Iranian rial" begins the same way.
        if place_rank < rank or (place_rank == rank and place_rank < 9 and rank):
            found.append((place_rank, place_in_order, replace(option, place=nearest)))
        elif rank < 9:
            found.append((rank, place_in_order, option))
    return MoneyList(others=tuple(option for _rank, _place, option in sorted(found, key=_by_rank)))


def _by_rank(item: tuple[int, int, MoneyOption]) -> tuple[int, int]:
    return item[:2]
