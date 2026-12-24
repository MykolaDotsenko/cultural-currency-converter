from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import in_place
from apps.common.data_text import local_text
from apps.common.date_text import date_range_text
from apps.exchange.domain import ConversionResult
from apps.exchange.money_context import MoneyContext, MoneyContextState


class SmartResultSummaryKind(StrEnum):
    IDENTITY = "identity"
    HISTORICAL = "historical"
    CACHED = "cached"


@dataclass(frozen=True, slots=True)
class SmartResultSummary:
    kind: SmartResultSummaryKind
    text: str


@dataclass(frozen=True, slots=True)
class PayingTip:
    """One reviewed fact worth knowing before spending, never a new calculation."""

    kind: str
    title: str
    text: str
    evidence_label: str
    evidence_url: str


def build_smart_result_summary(conversion: ConversionResult) -> SmartResultSummary | None:
    """Explain a result that is not an ordinary current rate.

    An ordinary conversion needs no extra sentence: the local value and paying advice under it
    already say what the amount means, and repeating them here would only push them down.
    """

    same_currency = conversion.quote.base_currency == conversion.quote.quote_currency

    if conversion.quote.historical:
        return SmartResultSummary(
            kind=SmartResultSummaryKind.HISTORICAL,
            text=(
                _(
                    "This is an exact 1:1 historical identity conversion; "
                    "it does not describe historical purchasing power."
                )
                if same_currency
                else _(
                    "This is a historical FX reference observation, not a measure of historical "
                    "purchasing power."
                )
            ),
        )
    if same_currency:
        return SmartResultSummary(
            kind=SmartResultSummaryKind.IDENTITY,
            text=(
                _(
                    "No exchange-rate lookup is needed because both sides use %(base_currency)s; the "
                    "amount remains exact 1:1."
                )
                % {"base_currency": conversion.quote.base_currency}
            ),
        )
    if conversion.stale:
        return SmartResultSummary(
            kind=SmartResultSummaryKind.CACHED,
            text=(
                _(
                    "Fresh provider data was unavailable, so this result uses a labelled cached "
                    "reference observation."
                )
            ),
        )
    return None


def build_paying_tips(
    conversion: ConversionResult,
    *,
    money_context: MoneyContext | None,
) -> tuple[PayingTip, ...]:
    """Return up to three reviewed facts about paying at the destination today.

    They describe the destination now, so a historical result never receives them.
    """

    if (
        conversion.quote.historical
        or money_context is None
        or money_context.conversion != conversion
        or money_context.destination_state is not MoneyContextState.AVAILABLE
        or money_context.destination_context is None
    ):
        return ()

    destination = money_context.destination_context
    tips: list[PayingTip] = []

    payment = destination.payment
    if payment is not None:
        reviewed = _("Reviewed %(date_format)s · %(source_name)s") % {
            "date_format": date_format(payment.verified_at, "SHORT_DATE_FORMAT"),
            "source_name": payment.source_name,
        }
        summary = payment.summary.strip() or payment.payment_customs.strip()
        if summary:
            tips.append(
                PayingTip(
                    kind="payment",
                    title=_("Paying %(country_in_sentence)s")
                    % {"country_in_sentence": in_place(destination.country_name)},
                    text=local_text(summary),
                    evidence_label=reviewed,
                    evidence_url=payment.source_url,
                )
            )
        # Being offered your own currency is only a question between two currencies.
        if (
            payment.dcc_warning.strip()
            and conversion.quote.base_currency != conversion.quote.quote_currency
        ):
            tips.append(
                PayingTip(
                    kind="card-terminal",
                    title=_("At the card terminal"),
                    text=local_text(payment.dcc_warning.strip()),
                    evidence_label=reviewed,
                    evidence_url=payment.source_url,
                )
            )

    calendar = destination.calendar
    if calendar is not None:
        upcoming = (*calendar.today, *calendar.upcoming)
        if upcoming:
            holiday = upcoming[0]
            tips.append(
                PayingTip(
                    kind="holiday",
                    title=_("Public holiday"),
                    text=(
                        _(
                            "%(name)s, %(date_range_text)s. Banks, shops and transport may keep other hours, so "
                            "check before you go."
                        )
                        % {
                            "name": local_text(holiday.name),
                            "date_range_text": date_range_text(
                                holiday.date, holiday.end_date, month="M"
                            ),
                        }
                    ),
                    evidence_label=local_text(holiday.source_name),
                    evidence_url=holiday.source_url,
                )
            )

    return tuple(tips)
