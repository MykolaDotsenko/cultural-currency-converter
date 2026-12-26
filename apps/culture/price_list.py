"""Everyday prices as a short list: one line per price, its place above and its sources below."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date
from decimal import Decimal

from django.utils.formats import date_format
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, pgettext_lazy

from apps.common.country_text import in_place, of_place
from apps.common.number_text import group_thousands
from apps.culture.models import (
    TypicalPriceCategory,
    TypicalPriceConfidence,
    TypicalPriceSourceClass,
)
from apps.culture.services import PurchaseEquivalent, TypicalPriceContext

_SOURCE_CLASS_TEXT = {
    TypicalPriceSourceClass.AUTHORITATIVE: gettext_lazy("official figure"),
    TypicalPriceSourceClass.CURATED_FACTUAL: gettext_lazy("checked fact"),
    TypicalPriceSourceClass.APPROXIMATE_CONTEXTUAL: gettext_lazy("approximate"),
}
_CONFIDENCE_TEXT = {
    TypicalPriceConfidence.LOW: pgettext_lazy("confidence", "Low"),
    TypicalPriceConfidence.MEDIUM: pgettext_lazy("confidence", "Medium"),
    TypicalPriceConfidence.HIGH: pgettext_lazy("confidence", "High"),
}


def category_name(category: str) -> str:
    """What a kind of price is called."""

    if category in TypicalPriceCategory.values:
        return str(TypicalPriceCategory(category).label)
    return category.replace("_", " ").capitalize()


def confidence_text(confidence: str) -> str:
    """How sure we are of a price, to stand before the word "confidence"."""

    return str(_CONFIDENCE_TEXT.get(confidence, confidence))


def source_quality_text(source_class: str) -> str:
    """How far to trust a price, in two words a reader already knows."""

    return str(_SOURCE_CLASS_TEXT.get(source_class, _("approximate")))


def price_amounts_text(price: TypicalPriceContext) -> str:
    """Write "140–350", not "140.00–350.00", unless one end really has a fraction."""

    amounts = [price.amount_low]
    if price.amount_high is not None and price.amount_high != price.amount_low:
        amounts.append(price.amount_high)
    whole = all(amount == amount.to_integral_value() for amount in amounts)
    places = Decimal(1) if whole else Decimal(1).scaleb(-price.currency_minor_units)
    return "\u2013".join(
        group_thousands(format(amount.quantize(places), "f")) for amount in amounts
    )


def _seen_text(days: Iterable[date]) -> str:
    """The month the prices were seen, or the first and the last of several months."""

    months = [date_format(day, "YEAR_MONTH_FORMAT") for day in sorted(days)]
    ends = months[:1] if months[0] == months[-1] else [months[0], months[-1]]
    return " \u2013 ".join(ends)


def build_price_groups(
    prices: Iterable[TypicalPriceContext],
    *,
    equivalent_text: Callable[[PurchaseEquivalent], str] | None = None,
) -> tuple[dict[str, object], ...]:
    """Group prices by the place they describe; never mix a city with its country.

    With ``equivalent_text`` each line answers how many the converted amount covers.
    """

    by_scope: dict[str, list[TypicalPriceContext]] = {}
    for price in prices:
        by_scope.setdefault(price.scope_label, []).append(price)

    groups = []
    for group in by_scope.values():
        first = group[0]
        is_national = not (first.city or first.city_slug)
        by_source: dict[tuple[object, ...], list[str]] = {}
        for price in group:
            key = (
                price.source_name,
                price.source_url,
                price.observed_at,
                price.source_class,
                price.confidence,
            )
            by_source.setdefault(key, []).append(price.label)
        groups.append(
            {
                "is_national": is_national,
                "title": (
                    _("For the whole of %(country_in_sentence)s")
                    % {"country_in_sentence": of_place(first.country_name)}
                    if is_national
                    else capfirst(in_place(first.city))
                ),
                "prices": tuple(
                    {
                        "label": price.label,
                        "detail": price.detail,
                        "amounts": price_amounts_text(price),
                        "currency_code": price.currency_code,
                        "equivalent": equivalent_text(price.equivalent) if equivalent_text else "",
                    }
                    for price in group
                ),
                "seen": _seen_text(price.observed_at for price in group),
                "sources": tuple(
                    {
                        # With a single source there is nothing to tell apart.
                        "covers": ", ".join(labels) if len(by_source) > 1 else "",
                        "name": name,
                        "url": url,
                        "observed": date_format(observed_at, "SHORT_DATE_FORMAT"),
                        "quality": (
                            _("%(source_quality_text)s, %(confidence)s confidence")
                            % {
                                "source_quality_text": source_quality_text(source_class),
                                "confidence": confidence_text(confidence).lower(),
                            }
                        ),
                    }
                    for (
                        name,
                        url,
                        observed_at,
                        source_class,
                        confidence,
                    ), labels in by_source.items()
                ),
            }
        )
    return tuple(groups)
