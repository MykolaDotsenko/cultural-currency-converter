"""Country-level reviewed money profile: provider-free, not a country price index."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.data_text import local_text
from apps.countries.main_city import main_city_slug
from apps.countries.models import CountryCurrency
from apps.countries.scene_presentation import country_gallery_components, country_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.countries.travel_notice import holidays_note
from apps.culture.calendar import CalendarContext
from apps.culture.currency_stories import CurrencyStories, currency_stories
from apps.culture.economic import EconomicContext
from apps.culture.fact_list import build_economic_facts, build_holiday_facts
from apps.culture.presentation import economic_metric_component, holiday_calendar_component
from apps.culture.price_list import build_price_groups, confidence_text
from apps.culture.price_quality import MAX_PRICE_KINDS
from apps.culture.services import (
    PaymentContext,
    TypicalPriceContext,
    build_destination_context,
    current_reviewed_prices,
    has_usable_source,
)
from apps.culture.time_machine_presentation import country_time_link


@dataclass(frozen=True, slots=True)
class CountryMoneyProfile:
    country_code: str
    country_name: str
    currency_code: str
    currency_name: str
    as_of: date
    prices: tuple[TypicalPriceContext, ...]
    payment: PaymentContext | None
    economic: EconomicContext | None
    calendar: CalendarContext | None
    # Slug and name of every city with checked prices of its own, the main one first.
    cities: tuple[tuple[str, str], ...]
    currency_stories: CurrencyStories


def _cities_with_prices(link: CountryCurrency, *, as_of: date) -> tuple[tuple[str, str], ...]:
    """Cities that earn a guide of their own: active, and priced in the country's money."""

    rows = current_reviewed_prices(as_of=as_of).filter(
        country=link.country,
        currency=link.currency,
        city_ref__country=link.country,
        city_ref__is_active=True,
    )
    found = {
        row.city_ref.slug: row.city_ref.name
        for row in rows
        if row.city_ref is not None and has_usable_source(row)
    }
    main = main_city_slug(link.country.iso2)
    return tuple(sorted(found.items(), key=lambda city: (city[0] != main, city[1])))


def build_country_money_profile(
    *, country_code: str, as_of: date | None = None
) -> CountryMoneyProfile | None:
    """Use canonical current country/currency and reviewed, bounded context.

    Some evidence is city-specific; the UI must never display those prices
    as a national average or infer affordability from a synthetic amount.
    """
    selected_date = as_of or timezone.localdate()
    link = (
        CountryCurrency.objects.current(selected_date)
        .primary()
        .filter(country__iso2=country_code.strip().upper(), country__is_active=True)
        .select_related("country", "currency")
        .first()
    )
    if link is None:
        return None
    context = build_destination_context(
        country_code=link.country.iso2,
        converted_amount=Decimal("0"),
        quote_currency=link.currency.code,
        as_of=selected_date,
        price_limit=MAX_PRICE_KINDS,
        holiday_days=90,
    )
    if context is None or not context.has_content:
        return None

    return CountryMoneyProfile(
        country_code=link.country.iso2,
        country_name=link.country.name,
        currency_code=link.currency.code,
        currency_name=link.currency.name,
        as_of=selected_date,
        prices=context.prices,
        payment=context.payment,
        economic=context.economic,
        calendar=context.calendar,
        cities=_cities_with_prices(link, as_of=selected_date),
        currency_stories=currency_stories((link.currency.code,))[link.currency.code],
    )


def build_country_money_profile_component(profile: CountryMoneyProfile) -> dict[str, object]:
    """Read-only presentation composed exclusively from source-labelled data."""
    prices = []
    for price in profile.prices:
        low = f"{price.amount_low:.{price.currency_minor_units}f}"
        high = (
            f"{price.amount_high:.{price.currency_minor_units}f}"
            if price.amount_high is not None and price.amount_high != price.amount_low
            else ""
        )
        is_national = not (price.city or price.city_slug)
        prices.append(
            {
                "label": price.label,
                "price_text": (
                    f"{low}–{high} {price.currency_code}"
                    if high
                    else f"{low} {price.currency_code}"
                ),
                "scope": price.scope_label,
                "is_national": is_national,
                "observed": date_format(price.observed_at, "SHORT_DATE_FORMAT"),
                "source_class": price.source_class.replace("_", " ").capitalize(),
                "confidence": confidence_text(price.confidence),
                "source_name": price.source_name,
                "source_url": price.source_url,
            }
        )

    payment = None
    if profile.payment is not None:
        rows = (
            (_("Cards"), local_text(profile.payment.payment_customs)),
            (_("Cash"), local_text(profile.payment.cash_usage)),
            (_("Cash machines"), local_text(profile.payment.atm_notes)),
            (_("Tipping"), local_text(profile.payment.tipping)),
            (_("Dynamic currency conversion"), local_text(profile.payment.dcc_warning)),
        )
        payment = {
            "summary": local_text(profile.payment.summary),
            "rows": tuple(
                {"label": label, "text": value} for label, value in rows if value.strip()
            ),
            "source_name": profile.payment.source_name,
            "source_url": profile.payment.source_url,
            "verified": date_format(profile.payment.verified_at, "SHORT_DATE_FORMAT"),
        }

    economic = None
    if profile.economic is not None:
        economic = {
            "inflation": (
                economic_metric_component(profile.economic.inflation)
                if profile.economic.inflation is not None
                else None
            ),
            "price_level": (
                economic_metric_component(profile.economic.price_level)
                if profile.economic.price_level is not None
                else None
            ),
        }
    calendar = holiday_calendar_component(profile.calendar)

    destination = profile.country_code
    converter_params = {
        "load": "1",
        "destination_country": destination,
        "destination_currency": profile.currency_code,
    }
    return {
        "country_code": destination,
        "country_name": profile.country_name,
        "currency_code": profile.currency_code,
        "currency_name": profile.currency_name,
        "currency_stories": profile.currency_stories,
        "time_machine": country_time_link(destination),
        "theme": country_theme_key(destination),
        "scene": country_scene_component(destination),
        "photos": country_gallery_components(destination),
        "as_of": date_format(profile.as_of, "SHORT_DATE_FORMAT"),
        "price_groups": build_price_groups(profile.prices),
        "prices": tuple(prices),
        "national_price_count": sum(int(row["is_national"]) for row in prices),
        "city_example_count": sum(int(not row["is_national"]) for row in prices),
        "reviewed_cities": tuple(
            {"name": name, "profile_url": reverse("city_money_profile", args=(destination, slug))}
            for slug, name in profile.cities
        ),
        "payment": payment,
        "economic": economic,
        "economic_facts": build_economic_facts(economic),
        "calendar": calendar,
        "holiday_facts": build_holiday_facts(calendar),
        "holidays_note": holidays_note(profile.country_code),
        "converter_url": f"{reverse('converter')}?{urlencode(converter_params)}",
        "budget_url": f"{reverse('destination_mode')}?{urlencode({'destination': destination})}",
        "compare_url": (
            f"{reverse('destination_comparison')}?{urlencode({'left_destination': destination})}"
        ),
    }
