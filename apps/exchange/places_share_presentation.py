"""Words and the picture for one sum in several places. It never says which place is better."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import country_in_sentence, local_name
from apps.common.data_text import local_text
from apps.common.number_text import group_thousands, shorten_rate
from apps.common.rate_sources import rate_sources_text
from apps.countries.place_photos import chosen_photo
from apps.countries.share_picture import DEFAULT_INK, PlacePlate, PlacesPicture, PlateLine
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.presentation import purchase_count_text
from apps.culture.services import calculate_purchase_equivalent
from apps.exchange.places_share_snapshot import (
    PlacesShareSnapshot,
    SharedPlace,
    SharedPrice,
    SharedPriceRow,
)

# Two large lines read on a phone; the page has the rest.
MAX_PICTURE_LINES = 2


@dataclass(frozen=True, slots=True)
class SharedPriceLine:
    category: str
    count: str
    price: str
    scope: str
    observed: str
    source_name: str
    source_url: str


@dataclass(frozen=True, slots=True)
class SharedPlaceCard:
    name: str
    country_code: str
    city_slug: str
    theme: str
    amount: str
    currency: str
    rate_line: str
    rate_date: str
    providers: str
    stale: bool
    prices: tuple[SharedPriceLine, ...]


@dataclass(frozen=True, slots=True)
class PlacesShareCard:
    question: str
    title: str
    description: str
    amount: str
    places: tuple[SharedPlaceCard, ...]
    dates_line: str


def _money(value: Decimal, minor_units: int) -> str:
    places = 0 if value == value.to_integral_value() else minor_units
    return group_thousands(f"{value:.{places}f}")


def _short_name(place: SharedPlace) -> str:
    """The city alone, or the country, the way a person asks about it."""

    name = place.name.partition(", ")[0]
    return local_name(name) if place.city_slug else country_in_sentence(place.name)


def _full_name(place: SharedPlace) -> str:
    city, _comma, country = place.name.partition(", ")
    # Singapore, Singapore says it twice.
    return local_name(city if city == country else place.name)


def _alternatives(names: list[str]) -> str:
    return _("%(value)s or %(names)s") % {"value": ", ".join(names[:-1]), "names": names[-1]}


def _price_line(
    row: SharedPriceRow, price: SharedPrice | None, place: SharedPlace
) -> SharedPriceLine | None:
    if price is None:
        return None
    low = _money(price.low, place.minor_units)
    high = _money(price.high, place.minor_units) if price.high not in (None, price.low) else ""
    return SharedPriceLine(
        category=str(row.category.label),
        count=purchase_count_text(
            calculate_purchase_equivalent(place.amount, price.low, price.high)
        ),
        price=f"{low}\u2013{high} {place.currency}" if high else f"{low} {place.currency}",
        scope=price.city or _("Whole country"),
        observed=date_format(price.observed_at, "YEAR_MONTH_FORMAT"),
        source_name=price.source_name,
        source_url=price.source_url,
    )


def _dates_line(places: tuple[SharedPlace, ...]) -> str:
    exchanged = [place.effective_date for place in places if place.provider_keys]
    if not exchanged:
        return _("The same currency everywhere, so nothing is exchanged")
    first, last = min(exchanged), max(exchanged)
    if first == last:
        return _("Rates of %(date_format)s") % {
            "date_format": date_format(first, "SHORT_DATE_FORMAT")
        }
    return _("Rates of %(date_format)s to %(date_format_2)s") % {
        "date_format": date_format(first, "SHORT_DATE_FORMAT"),
        "date_format_2": date_format(last, "SHORT_DATE_FORMAT"),
    }


def build_places_share_card(snapshot: PlacesShareSnapshot) -> PlacesShareCard:
    amount = f"{_money(snapshot.amount, snapshot.minor_units)} {snapshot.currency}"
    question = _("%(amount)s in %(places)s?") % {
        "amount": amount,
        "places": _alternatives([_short_name(place) for place in snapshot.places]),
    }
    cards = []
    for index, place in enumerate(snapshot.places):
        same = place.currency == snapshot.currency
        lines = (_price_line(row, row.prices[index], place) for row in snapshot.rows)
        cards.append(
            SharedPlaceCard(
                name=_full_name(place),
                country_code=place.country_code,
                city_slug=place.city_slug,
                theme=country_theme_key(place.country_code),
                amount=_money(place.amount, place.minor_units),
                currency=place.currency,
                rate_line=(
                    _("The same currency, nothing is exchanged")
                    if same
                    else f"1 {snapshot.currency} = {shorten_rate(place.rate)} {place.currency}"
                ),
                rate_date="" if same else date_format(place.effective_date, "SHORT_DATE_FORMAT"),
                providers=rate_sources_text(place.provider_keys),
                stale=place.stale,
                prices=tuple(line for line in lines if line is not None),
            )
        )
    sums = "; ".join(f"{card.name}: {card.amount} {card.currency}" for card in cards)
    dates = _dates_line(snapshot.places)
    return PlacesShareCard(
        question=question,
        title=_("%(question)s · Cultural Currency Converter") % {"question": question},
        description=f"{sums}. {dates}.",
        amount=amount,
        places=tuple(cards),
        dates_line=dates,
    )


def build_places_picture(card: PlacesShareCard) -> PlacesPicture:
    # Narrow columns have no room for the word, and the licence next to a name says the same.
    credit = "Photo: " if len(card.places) == 2 else ""
    plates = []
    for place in card.places:
        profile = country_theme_profile(place.country_code)
        photo = chosen_photo(place.country_code, place.city_slug)
        plates.append(
            PlacePlate(
                name=place.name,
                figure=f"{place.amount} {place.currency}",
                lines=tuple(
                    PlateLine(line.category, f"{line.count[0].lower()}{line.count[1:]}")
                    for line in place.prices[:MAX_PICTURE_LINES]
                ),
                ink=profile.note_hex if profile else DEFAULT_INK,
                currency_code=place.currency,
                photo=photo.file if photo else None,
                photo_caption=f"{local_text(photo.title)}. {credit}{photo.author_line}"
                if photo
                else "",
            )
        )
    return PlacesPicture(
        title=card.question,
        places=tuple(plates),
        footnote=_("%(dates_line)s. Counts use typical local prices.")
        % {"dates_line": card.dates_line},
    )
