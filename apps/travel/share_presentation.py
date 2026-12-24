from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from apps.common.country_text import local_name
from apps.common.dates import moment_text
from apps.common.number_text import group_thousands, shorten_rate
from apps.common.rate_sources import rate_sources_text
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.travel.models import SavedScenarioKind
from apps.travel.share_snapshot import PLAN_SCOPE, PURCHASE_SCOPE, ScenarioShareSnapshot


@dataclass(frozen=True, slots=True)
class ScenarioShareCard:
    kind_label: str
    scope_label: str
    input_text: str
    output_text: str
    relation_label: str
    relation_symbol: str
    rate_line: str
    status_label: str
    effective_date_label: str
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


def _scope_text(label: str) -> str:
    """The signed snapshot keeps English, so each reader sees the place in their own language."""

    name = label.removesuffix(PURCHASE_SCOPE)
    if name != label:
        return _("%(name)s purchase") % {"name": local_name(name)}
    return _("Saved travel-money plan") if label == PLAN_SCOPE else local_name(label)


def build_scenario_share_card(snapshot: ScenarioShareSnapshot) -> ScenarioShareCard:
    scope_label = _scope_text(snapshot.scope_label)
    exact = snapshot.exact
    kind_label = (
        _("A purchase") if snapshot.kind == SavedScenarioKind.SHOPPING else _("Money for a trip")
    )
    input_text = f"{_decimal_text(snapshot.input_amount)} {snapshot.base_currency}"
    output_text = f"{_decimal_text(snapshot.output_amount)} {snapshot.quote_currency}"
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
        status_label = _("Last rate we had") if snapshot.stale else _("Reference rate")
        trust_note = _("Banks, cards and exchange offices use their own rates and may add fees.")

    effective_date_label = date_format(snapshot.effective_date, "SHORT_DATE_FORMAT")
    fetched_at_label = moment_text(snapshot.fetched_at)
    title = _("%(scope_label)s · %(kind_label)s · Cultural Currency Converter") % {
        "scope_label": scope_label,
        "kind_label": kind_label,
    }
    description = (
        f"{scope_label}: {input_text} {relation_label} {output_text}. "
        f"{status_label}, {effective_date_label}."
    )

    return ScenarioShareCard(
        kind_label=kind_label,
        scope_label=scope_label,
        input_text=input_text,
        output_text=output_text,
        relation_label=relation_label,
        relation_symbol=relation_symbol,
        rate_line=rate_line,
        status_label=status_label,
        effective_date_label=effective_date_label,
        provider_label=provider_label,
        fetched_at_label=fetched_at_label,
        trust_note=trust_note,
        title=title,
        description=description,
        output_currency=snapshot.quote_currency,
    )


def build_scenario_share_picture(card: ScenarioShareCard) -> SharePicture:
    return SharePicture(
        kicker=card.scope_label,
        title=(_("%(amount)s is") if card.relation_symbol == "=" else _("%(amount)s is about"))
        % {"amount": card.input_text},
        figure=card.output_text,
        lines=(card.rate_line, f"{card.status_label}, {card.effective_date_label}"),
        footnote=_("%(trust_note)s Cultural Currency Converter") % {"trust_note": card.trust_note},
        ink=DEFAULT_INK,
        currency_code=card.output_currency,
    )
