from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.common.country_text import in_place, local_name
from apps.common.data_text import local_text
from apps.common.number_text import bare_amount, money_text, plain_amount
from apps.common.rate_sources import rate_sources_text
from apps.countries.models import Country, Currency
from apps.culture.cash import load_cash
from apps.culture.models import CulturalProfile
from apps.culture.tipping import TipHabit
from apps.exchange.bill import ROUND_THE_BILL, Bill
from apps.exchange.domain import RateQuote
from apps.exchange.wallet_presentation import wallet_url

_ALWAYS_OFFERED = (Decimal(0), Decimal(5), Decimal(10), Decimal(15), Decimal(20))


def tip_key(tip: Decimal | str) -> str:
    return tip if isinstance(tip, str) else bare_amount(tip.normalize())


def tip_choices(habit: TipHabit, chosen: Decimal | str) -> tuple[dict[str, object], ...]:
    """The same row everywhere, so that a hand finds it; what is usual there is marked."""

    offered = {*_ALWAYS_OFFERED, *(habit.usual or ())}
    if isinstance(chosen, Decimal):
        offered.add(chosen)
    rows = [
        {
            "key": tip_key(percent),
            "label": f"{plain_amount(percent.normalize())} %" if percent else _("No tip"),
            "usual": bool(habit.usual and habit.usual[0] <= percent <= habit.usual[1]),
            "chosen": percent == chosen,
        }
        for percent in sorted(offered)
    ]
    rows.append(
        {
            "key": ROUND_THE_BILL,
            "label": _("Round up"),
            "usual": False,
            "chosen": chosen == ROUND_THE_BILL,
        }
    )
    return tuple(rows)


def build_custom_component(
    country: Country, profile: CulturalProfile | None, habit: TipHabit
) -> dict[str, object]:
    """What the official page says, in its own words. Silence is told, not filled."""

    text = local_text(profile.tipping) if profile and profile.tipping else ""
    return {
        "place": in_place(country.name),
        "text": text,
        "marked": habit.usual is not None,
        "source_name": profile.source_name if text else "",
        "source_url": profile.source_url if text else "",
        "verified": date_format(profile.verified_at, "SHORT_DATE_FORMAT") if text else "",
    }


def build_bill_component(
    bill: Bill,
    *,
    country: Country,
    there: Currency,
    home: Currency,
    quote: RateQuote | None,
    units_per_home: Decimal | None,
    tip: Decimal | str,
) -> dict[str, object]:
    same_money = there.code == home.code

    def local(value: Decimal) -> str:
        return f"{money_text(value, minor_units=there.minor_units)} {there.code}"

    def mine(value: Decimal) -> str:
        if same_money or units_per_home is None:
            return ""
        return f"{money_text(value / units_per_home, minor_units=home.minor_units)} {home.code}"

    query = urlencode(
        {
            "country": country.iso2,
            "home": home.code,
            "amount": bare_amount(bill.amount),
            "people": bill.people,
            "tip": tip_key(tip),
        }
    )
    percent = f"{plain_amount(bill.percent.normalize())} %"
    return {
        "country": local_name(country.name),
        "code": there.code,
        "amount": local(bill.amount),
        "tip": local(bill.tip) if bill.tip else "",
        "percent": percent,
        "total": local(bill.total),
        "total_mine": mine(bill.total),
        "each": local(bill.each),
        "each_mine": mine(bill.each),
        "people": bill.people,
        "split": ngettext("for %(count)s person", "each of %(count)s people", bill.people)
        % {"count": bill.people},
        "no_rate": not same_money and units_per_home is None,
        "rate_date": date_format(quote.effective_date, "SHORT_DATE_FORMAT") if quote else "",
        "rate_source": rate_sources_text(quote.provider_keys) if quote else "",
        "url": f"{reverse('bill')}?{query}",
        "show_url": f"{reverse('bill_to_show')}?{query}",
        "wallet_url": wallet_url(there.code, home.code, amount=bare_amount(bill.total))
        if there.code in load_cash()
        else "",
    }
