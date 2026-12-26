"""The facts of an explanation in the words of a page, in the reader's language.

A packet states its facts for a model: exact, in English, with codes and ISO dates. When no model
answers, a person reads the same facts, so each one also gets a sentence written for people. The
model never sees these sentences.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from decimal import Decimal

from django.utils.translation import gettext as _

from apps.common.country_text import in_place, local_name
from apps.common.counts import days_text, people_text
from apps.common.data_text import local_text
from apps.common.date_text import date_range_text
from apps.common.number_text import plain_amount, shorten_rate
from apps.culture.price_list import category_name, price_amounts_text
from apps.culture.services import DestinationContext, PaymentContext
from apps.exchange.ai.contracts import GroundedFact
from apps.exchange.budget import BudgetInterpretation, BudgetInterpretationState
from apps.exchange.comparison import DestinationComparison, DestinationComparisonSide
from apps.exchange.domain import ConversionResult
from apps.exchange.enough_presentation import level_text

# A reviewed sentence may be long, and a signed packet has a limit for each of its texts.
_LONGEST = 700


def with_reader_text(
    facts: Iterable[GroundedFact], sentences: Mapping[str, str]
) -> list[GroundedFact]:
    """Give the facts their sentences. A fact without one is read as it is stated."""

    return [replace(fact, shown=_short(sentences.get(fact.id, ""))) for fact in facts]


def budget_sentences(
    place: str, conversion: ConversionResult, budget: BudgetInterpretation
) -> dict[str, str]:
    money = budget.currency_code
    sentences = {
        "destination_scope": _("This budget is for %(place)s.") % {"place": local_name(place)},
        "conversion": _("%(given)s is %(result)s at the reference rate.")
        % {"given": _given(conversion), "result": _result(conversion)},
        "rate": _rate(conversion),
        "available_budget": _("You have %(amount)s for the whole stay.")
        % {"amount": _money(budget.available_destination_budget, money)},
        "trip_assumptions": _("Counted for: %(days)s, %(people)s.")
        % {"days": days_text(budget.duration_days), "people": people_text(budget.travelers)},
        "daily_amount": _("That is %(amount)s a day for each person.")
        % {"amount": _money(budget.daily_budget_per_person, money)},
        "basket_range": _basket(budget),
        "basket_scope": _(
            "Only the things you chose are counted. A hotel, flights and shopping are not."
        ),
        "coverage": _coverage(budget),
        "band": (
            _("For these things alone the answer is: %(level)s.")
            % {"level": str(level_text(budget.level)).lower()}
            if budget.level is not None
            else _("There is no answer while a price is missing.")
        ),
        "trust_boundary": _(
            "This compares your money with a few everyday prices. It is not the cost of the whole "
            "trip and not advice."
        ),
        "provenance_scope": _("Every price on the page has its place, date and source."),
    }
    for index, line in enumerate(budget.lines, start=1):
        sentences[f"basket_line_{index}"] = _(
            "%(thing)s, %(units)s a day for each person: %(amount)s in all. "
            "Price: %(place)s, %(day)s."
        ) % {
            "thing": category_name(line.category),
            "units": plain_amount(line.units_per_person_per_day),
            "amount": _range(line.total_low, line.total_high, line.currency_code),
            "place": local_name(line.scope_label),
            "day": date_range_text(line.observed_at),
        }
    return sentences


def comparison_sentences(
    comparison: DestinationComparison, *, left: str, right: str
) -> dict[str, str]:
    stay = comparison.assumptions
    sentences = {
        "comparison_scope": _("The same %(amount)s in two places: %(first)s and %(second)s.")
        % {
            "amount": _money(comparison.source_amount, comparison.source_currency_code),
            "first": local_name(left),
            "second": local_name(right),
        },
        "shared_assumptions": _(
            "Counted the same way for both: %(days)s, %(people)s and the same things a day."
        )
        % {"days": days_text(stay.duration_days), "people": people_text(stay.travelers)},
        "comparison_coverage": (
            _("Both places have a checked price for every chosen thing.")
            if comparison.coverage_complete
            else _("Some prices are missing. We name the gap and do not guess.")
        ),
        "trust_boundary": _(
            "We do not pick a winner and do not call a place cheap or expensive. You decide."
        ),
        "provenance_scope": _(
            "On the page each place keeps its own currency, date of the rate, prices and sources."
        ),
    }
    for prefix, name, side in (
        ("left", left, comparison.left),
        ("right", right, comparison.right),
    ):
        sentences |= _side_sentences(prefix, local_name(name), side)
    return sentences


def explore_sentences(place: str, context: DestinationContext) -> dict[str, str]:
    sentences = {
        "destination_scope": _("We have checked how people pay and what things cost %(in_place)s.")
        % {"in_place": in_place(place)}
        if context.payment and context.prices
        else _("This is what we have checked so far %(in_place)s.") % {"in_place": in_place(place)},
        "as_of": _("The guide shows what is known on %(day)s.")
        % {"day": date_range_text(context.as_of)},
        "review_scope": _("Only facts with a source and a date that is not too old are shown."),
        "trust_boundary": _(
            "This only retells the facts of the guide. It adds no prices, rates or rankings."
        ),
        "provenance_scope": _("Every fact in the guide has its source and date."),
        "payment_absence": _("We have no checked payment advice for this place yet."),
        "price_absence": _("We have no checked price for this place yet."),
        "national_fallback": _("At least one price is for the whole country, not for the city."),
    }
    if context.payment is not None:
        advice = context.payment
        sentences |= {
            "payment_summary": local_text(advice.summary),
            "payment_customs": local_text(advice.payment_customs),
            "cash_usage": local_text(advice.cash_usage),
            "atm_notes": local_text(advice.atm_notes),
            "tipping": local_text(advice.tipping),
            "dcc_warning": local_text(advice.dcc_warning),
            "payment_verified": _("The payment advice was checked on %(day)s.")
            % {"day": date_range_text(advice.verified_at.date())},
        }
    for index, price in enumerate(context.prices, start=1):
        sentences[f"price_{index}"] = _("%(thing)s: %(amount)s. Price: %(place)s, %(day)s.") % {
            "thing": local_text(price.label),
            "amount": f"{price_amounts_text(price)}\u00a0{price.currency_code}",
            "place": local_name(price.city if price.city_slug else price.country_name),
            "day": date_range_text(price.observed_at),
        }
    return sentences


def _side_sentences(prefix: str, name: str, side: DestinationComparisonSide) -> dict[str, str]:
    def about(sentence: str) -> str:
        return _("%(place)s: %(sentence)s") % {"place": name, "sentence": sentence}

    budget = side.budget
    daily = _("%(amount)s a day for each person.") % {
        "amount": _money(budget.daily_budget_per_person, budget.currency_code)
    }
    return {
        f"{prefix}_conversion": about(
            f"{_given(side.conversion)} = {_result(side.conversion)}. {_rate(side.conversion)}"
        ),
        f"{prefix}_budget": about(f"{daily} {_basket(budget)}"),
        f"{prefix}_coverage": about(_coverage(budget)),
        **{key: about(text) for key, text in _advice(prefix, side.payment_guidance).items()},
    }


def _advice(prefix: str, payment: PaymentContext | None) -> dict[str, str]:
    if payment is None:
        return {f"{prefix}_payment": _("We have no checked payment advice for this place yet.")}
    said = {
        f"{prefix}_payment": payment.summary or payment.payment_customs or payment.cash_usage,
        f"{prefix}_payment_cards": payment.payment_customs,
        f"{prefix}_payment_cash": payment.cash_usage,
        f"{prefix}_payment_atm": payment.atm_notes,
        f"{prefix}_payment_tipping": payment.tipping,
        f"{prefix}_payment_dcc": payment.dcc_warning,
    }
    return {key: local_text(text) for key, text in said.items() if text and text.strip()}


def _basket(budget: BudgetInterpretation) -> str:
    if not budget.known_reference_total_high:
        return _("None of the chosen things has a checked price here yet.")
    return _("The chosen things with a checked price cost %(amount)s in all.") % {
        "amount": _range(
            budget.known_reference_total_low,
            budget.known_reference_total_high,
            budget.currency_code,
        )
    }


def _coverage(budget: BudgetInterpretation) -> str:
    if budget.state is BudgetInterpretationState.COMPLETE:
        return _("Every chosen thing has a checked price.")
    missing = ", ".join(category_name(name).lower() for name in budget.missing_categories)
    return _("No checked price yet for: %(things)s.") % {"things": missing}


def _given(conversion: ConversionResult) -> str:
    return _money(conversion.input_amount, conversion.quote.base_currency)


def _result(conversion: ConversionResult) -> str:
    return _money(conversion.output_amount, conversion.quote.quote_currency)


def _rate(conversion: ConversionResult) -> str:
    quote = conversion.quote
    return _("The rate is 1 %(base)s = %(rate)s %(quote)s, seen on %(day)s.") % {
        "base": quote.base_currency,
        "rate": shorten_rate(quote.rate),
        "quote": quote.quote_currency,
        "day": date_range_text(quote.effective_date),
    }


def _money(amount: Decimal, code: str) -> str:
    return f"{plain_amount(amount)}\u00a0{code}"


def _range(low: Decimal, high: Decimal, code: str) -> str:
    if low == high:
        return _money(low, code)
    return f"{plain_amount(low)}\u2013{_money(high, code)}"


def _short(text: str) -> str:
    return text if len(text) <= _LONGEST else text[: _LONGEST - 2].rstrip() + " …"
