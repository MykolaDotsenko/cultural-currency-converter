from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from apps.culture.calendar import CalendarContext, PublicHolidayContextItem
from apps.culture.services import (
    DestinationContext,
    PaymentContext,
)
from apps.exchange.domain import DEFAULT_SOURCE_POLICY, ConversionResult, RateQuote
from apps.exchange.money_context import MoneyContext, MoneyContextState
from apps.exchange.result_summary import (
    SmartResultSummaryKind,
    build_paying_tips,
    build_smart_result_summary,
)


def _conversion(
    *,
    base: str = "EUR",
    quote: str = "JPY",
    output: Decimal = Decimal("17450"),
    historical: bool = False,
    stale: bool = False,
) -> ConversionResult:
    return ConversionResult(
        input_amount=Decimal("100"),
        output_amount=output,
        quote=RateQuote(
            base_currency=base,
            quote_currency=quote,
            rate=Decimal("1") if base == quote else Decimal("174.50"),
            requested_date=date(1998, 6, 14) if historical else None,
            effective_date=date(1998, 6, 12) if historical else date(2026, 9, 18),
            fetched_at=datetime(2026, 10, 1, 8, tzinfo=UTC),
            provider_policy=DEFAULT_SOURCE_POLICY,
            provider_keys=() if base == quote else ("ecb",),
            historical=historical,
        ),
        stale=stale,
    )


def _payment() -> PaymentContext:
    return PaymentContext(
        summary="Reviewed payment context.",
        payment_customs="Cards are commonly accepted.",
        cash_usage="Cash remains useful.",
        tipping="Tipping is generally not practiced.",
        atm_notes="Check disclosed ATM fees.",
        dcc_warning="Prefer the local currency when DCC is offered.",
        source_name="Official payment source",
        source_url="https://example.org/payment",
        verified_at=datetime(2026, 9, 20, 8, tzinfo=UTC),
    )


def _context(
    conversion: ConversionResult,
    *,
    payment: PaymentContext | None = None,
    calendar: CalendarContext | None = None,
) -> MoneyContext:
    destination = DestinationContext(
        country_code="JP",
        country_name="Japan",
        as_of=date(2026, 10, 1),
        payment=payment,
        prices=(),
        calendar=calendar,
        city_slug="tokyo",
        city_name="Tokyo",
    )
    return MoneyContext(
        conversion=conversion,
        destination_country_code="JP",
        destination_city_slug="tokyo",
        as_of=date(2026, 10, 1),
        destination_context=destination,
        destination_state=MoneyContextState.AVAILABLE,
    )


def test_stale_reference_is_labelled_as_cached():
    conversion = _conversion(stale=True)
    summary = build_smart_result_summary(conversion)

    assert summary.kind is SmartResultSummaryKind.CACHED
    assert "labelled cached reference observation" in summary.text


def test_historical_reference_never_uses_current_local_value_as_purchasing_power():
    conversion = _conversion(historical=True)
    summary = build_smart_result_summary(conversion)

    assert summary.kind is SmartResultSummaryKind.HISTORICAL
    assert summary.text == (
        "This is a historical FX reference observation, not a measure of historical "
        "purchasing power."
    )


def test_same_currency_summary_is_exact_and_provider_free():
    conversion = _conversion(base="EUR", quote="EUR", output=Decimal("100"))
    summary = build_smart_result_summary(conversion)

    assert summary.kind is SmartResultSummaryKind.IDENTITY
    assert summary.text == (
        "No exchange-rate lookup is needed because both sides use EUR; the amount remains exact 1:1."
    )


def test_historical_identity_keeps_purchasing_power_boundary():
    conversion = _conversion(
        base="EUR",
        quote="EUR",
        output=Decimal("100"),
        historical=True,
    )
    summary = build_smart_result_summary(conversion)

    assert summary.kind is SmartResultSummaryKind.HISTORICAL
    assert "exact 1:1 historical identity conversion" in summary.text
    assert "does not describe historical purchasing power" in summary.text


def _holiday_calendar() -> CalendarContext:
    return CalendarContext(
        as_of=date(2026, 10, 1),
        today=(),
        upcoming=(
            PublicHolidayContextItem(
                date=date(2026, 10, 3),
                name="Reviewed national holiday",
                holiday_types=("Public",),
                source_name="Holiday source",
                source_url="https://example.org/holiday",
            ),
        ),
        window_days=30,
    )


def test_ordinary_current_result_needs_no_extra_sentence():
    assert build_smart_result_summary(_conversion()) is None


def test_paying_tips_carry_reviewed_payment_terminal_and_holiday_facts():
    conversion = _conversion()
    tips = build_paying_tips(
        conversion,
        money_context=_context(conversion, payment=_payment(), calendar=_holiday_calendar()),
    )

    assert [tip.kind for tip in tips] == ["payment", "card-terminal", "holiday"]
    assert tips[0].title == "Paying in Japan"
    assert tips[0].text == "Reviewed payment context."
    assert tips[0].evidence_label == "Reviewed 20 Sep 2026 · Official payment source"
    assert "Prefer the local currency" in tips[1].text
    assert "Reviewed national holiday, 3 Oct 2026" in tips[2].text
    assert "check before you go" in tips[2].text
    assert tips[2].evidence_url == "https://example.org/holiday"


def test_same_currency_trip_keeps_payment_advice_without_a_currency_choice_warning():
    conversion = _conversion(base="EUR", quote="EUR", output=Decimal("100"))
    tips = build_paying_tips(conversion, money_context=_context(conversion, payment=_payment()))

    assert [tip.kind for tip in tips] == ["payment"]


def test_paying_tips_fail_closed_on_historical_missing_or_mismatched_context():
    conversion = _conversion()
    context = _context(conversion, payment=_payment(), calendar=_holiday_calendar())

    assert build_paying_tips(_conversion(historical=True), money_context=context) == ()
    assert build_paying_tips(_conversion(output=Decimal("34900")), money_context=context) == ()
    assert build_paying_tips(conversion, money_context=None) == ()
