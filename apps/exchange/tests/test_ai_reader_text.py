# ruff: noqa: RUF001
"""What a person reads when no model answers: the same facts, in the words of the page."""

import json
import re
from decimal import Decimal

import pytest
from django.utils.translation import override

from apps.exchange.ai.contextual import (
    BUDGET_AI_CAPABILITY,
    BudgetExplanationIntent,
    ComparisonExplanationIntent,
    build_budget_explanation_packet,
    build_comparison_explanation_packet,
    build_contextual_fallback_result,
    contextual_intent_label,
)
from apps.exchange.ai.packet_tokens import build_grounded_packet_token, load_grounded_packet_token
from apps.exchange.ai.validation import _FORBIDDEN_UKRAINIAN
from apps.exchange.budget import interpret_budget
from apps.exchange.comparison import compare_destinations
from apps.exchange.tests.test_contextual_ai import _assumptions, _context


def _tokyo():
    return _context(
        country_code="JP",
        country_name="Japan",
        currency_code="JPY",
        output_amount=Decimal("17450"),
        minor_units=0,
        city_name="Tokyo",
        city_slug="tokyo",
    )


def _budget_packet(intent=BudgetExplanationIntent.OVERVIEW):
    context = _tokyo()
    budget = interpret_budget(context, assumptions=_assumptions(), destination_minor_units=0)
    return build_budget_explanation_packet(context, budget, intent=intent, locale="uk")


def _comparison_packet(intent):
    norway = _context(
        country_code="NO",
        country_name="Norway",
        currency_code="NOK",
        output_amount=Decimal("1200"),
        minor_units=2,
        categories=("coffee",),
        payment=False,
    )
    comparison = compare_destinations(
        _tokyo(), norway, assumptions=_assumptions(), left_minor_units=0, right_minor_units=2
    )
    return build_comparison_explanation_packet(
        comparison,
        left_destination_name="Tokyo, Japan",
        right_destination_name="Norway",
        intent=intent,
        locale="uk",
    )


def _sentences(packet):
    result = build_contextual_fallback_result(packet, reason="disabled")
    return [
        insight.text
        for insight in (
            result.short_answer,
            *result.key_factors,
            result.watch_out_for,
            result.next_step,
        )
    ]


def test_every_fact_of_a_budget_is_ukrainian_on_a_ukrainian_page():
    with override("uk"):
        packet = _budget_packet()
        sentences = _sentences(packet)

    assert sentences[0] == "На всю поїздку у вас є 17\u00a0450\u00a0JPY."
    assert "Курс: 1 EUR = 174,5 JPY, 1 жовтня 2026." in {fact.text for fact in packet.facts}
    for fact in packet.facts:
        assert re.search("[а-яі]", fact.text), fact.id


@pytest.mark.parametrize("intent", list(ComparisonExplanationIntent))
def test_every_answer_about_two_places_is_ukrainian(intent):
    with override("uk"):
        sentences = _sentences(_comparison_packet(intent))

    # The payment advice of this test is not in the catalogue of reviewed texts.
    ours = [text for text in sentences if "Reviewed payment context" not in text]
    assert len(ours) >= 4
    for sentence in ours:
        assert re.search("[а-яі]", sentence), sentence


def test_a_missing_price_is_named():
    with override("uk"):
        sentences = _sentences(_comparison_packet(ComparisonExplanationIntent.COVERAGE))

    assert "Норвегія: Ще немає перевіреної ціни на:" in sentences[1]


def test_the_model_never_gets_the_sentences_of_the_page():
    with override("uk"):
        packet = _budget_packet()

    asked = json.loads(packet.canonical_json())
    assert all(set(fact) == {"id", "statement"} for fact in asked["facts"])
    stated = json.dumps(asked["facts"], ensure_ascii=False)
    assert not [fact.shown for fact in packet.facts if fact.shown in stated]


def test_a_signed_packet_keeps_the_sentences_with_their_spaces():
    with override("uk"):
        packet = _budget_packet()
        token = build_grounded_packet_token(packet, capability=BUDGET_AI_CAPABILITY)

    assert load_grounded_packet_token(token, expected_capability=BUDGET_AI_CAPABILITY) == packet


def test_the_question_is_shown_as_it_was_chosen():
    with override("uk"):
        assert contextual_intent_label(_budget_packet()) == "Пояснити цей бюджет"


@pytest.mark.parametrize(
    "sentence",
    [
        "Курс змінився через те, що банк підняв ставку.",
        "Варто обміняти гроші зараз.",
        "Зараз найкращий час для обміну.",
        "Токіо — найдешевше місто.",
        "Це вигідніший варіант.",
    ],
)
def test_ukrainian_answers_have_the_same_limits(sentence):
    assert _FORBIDDEN_UKRAINIAN.search(sentence.casefold())


def test_plain_ukrainian_facts_pass():
    with override("uk"):
        texts = [fact.text for fact in _budget_packet().facts]
        texts += [
            fact.text for fact in _comparison_packet(ComparisonExplanationIntent.PAYMENT).facts
        ]

    assert not [text for text in texts if _FORBIDDEN_UKRAINIAN.search(text.casefold())]
