from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from apps.common.dates import moment_text
from apps.common.number_text import group_thousands, shorten_rate
from apps.common.rate_sources import rate_sources_text
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.exchange.domain import ObservationGranularity
from apps.exchange.period_text import period_text
from apps.exchange.share_snapshot import ConversionShareSnapshot


@dataclass(frozen=True, slots=True)
class ConversionShareCard:
    input_text: str
    output_text: str
    relation_label: str
    relation_symbol: str
    rate_line: str
    status_label: str
    effective_date_label: str
    requested_date_label: str
    provider_label: str
    fetched_at_label: str
    trust_note: str
    title: str
    description: str
    output_currency: str


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return group_thousands(text or "0")


def build_conversion_share_card(snapshot: ConversionShareSnapshot) -> ConversionShareCard:
    exact = snapshot.exact
    periodic = snapshot.historical and snapshot.observation_granularity in {
        ObservationGranularity.MONTHLY,
        ObservationGranularity.QUARTERLY,
    }

    input_text = f"{_decimal_text(snapshot.input_amount)} {snapshot.base_currency}"
    output_amount = _decimal_text(snapshot.output_amount)
    output_text = f"{output_amount} {snapshot.quote_currency}"
    relation_label = pgettext("sum", "equals") if exact else pgettext("sum", "approximately")
    relation_symbol = "=" if exact else "≈"
    rate_line = (
        f"1 {snapshot.base_currency} = {shorten_rate(snapshot.rate)} {snapshot.quote_currency}"
    )

    if exact:
        status_label = _("Same currency")
        provider_label = ""
        trust_note = _("Both sides use the same currency, so nothing is exchanged.")
    else:
        provider_label = rate_sources_text(snapshot.provider_keys)
        if snapshot.historical:
            if periodic:
                period = period_text(snapshot.observation_granularity)
                status_label = _("%(period)s rate") % {"period": period}
            else:
                status_label = _("Rate of that day")
            trust_note = _("This is a rate from the past, not today's.")
        elif snapshot.stale:
            status_label = _("Last rate we had")
            trust_note = _(
                "A newer rate could not be read when this was shared, so it may differ from the "
                "rate of that day."
            )
        else:
            status_label = _("Reference rate")
            trust_note = _(
                "Banks, cards and exchange offices use their own rates and may add fees."
            )

    effective_date_label = date_format(snapshot.effective_date, "SHORT_DATE_FORMAT")
    requested_date_label = (
        date_format(snapshot.requested_date, "SHORT_DATE_FORMAT")
        if snapshot.requested_date is not None
        else ""
    )
    fetched_at_label = moment_text(snapshot.fetched_at)
    title = _("%(input_text)s → %(output_text)s · Cultural Currency Converter") % {
        "input_text": input_text,
        "output_text": output_text,
    }
    description = (
        f"{input_text} {relation_label} {output_text}. {status_label}, {effective_date_label}."
    )

    return ConversionShareCard(
        input_text=input_text,
        output_text=output_text,
        relation_label=relation_label,
        relation_symbol=relation_symbol,
        rate_line=rate_line,
        status_label=status_label,
        effective_date_label=effective_date_label,
        requested_date_label=requested_date_label,
        provider_label=provider_label,
        fetched_at_label=fetched_at_label,
        trust_note=trust_note,
        title=title,
        description=description,
        output_currency=snapshot.quote_currency,
    )


def build_conversion_share_picture(card: ConversionShareCard) -> SharePicture:
    return SharePicture(
        kicker=_("Cultural Currency Converter"),
        title=(_("%(amount)s is") if card.relation_symbol == "=" else _("%(amount)s is about"))
        % {"amount": card.input_text},
        figure=card.output_text,
        lines=(card.rate_line, f"{card.status_label}, {card.effective_date_label}"),
        footnote=card.trust_note,
        ink=DEFAULT_INK,
        currency_code=card.output_currency,
    )
