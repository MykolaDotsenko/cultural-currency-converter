from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.common.country_text import in_place, local_name
from apps.common.number_text import bare_amount, group_thousands, money_text, plain_amount
from apps.common.rate_sources import rate_sources_text
from apps.countries.models import Currency
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_profile
from apps.culture.cash import Cash
from apps.culture.currency_stories import spoken_name
from apps.culture.models import TypicalPriceCategory
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateQuote
from apps.exchange.money_feel_presentation import plain_number
from apps.exchange.wallet import Buys, Piece, Wallet

_WAVES = 3
_SMALLEST_SHOWN = Decimal("0.01")


def wallet_url(there: str, home: str = "", *, amount: str = "", name: str = "wallet") -> str:
    query = {"there": there}
    if home:
        query["home"] = home
    if amount:
        query["sum"] = amount
    return f"{reverse(name)}?{urlencode(query)}"


def buys_text(buys: Buys | None) -> str:
    """ "Pays for 2 meals out". Every kind is a whole sentence, since languages bend the words."""

    if buys is None:
        return ""
    count = buys.count
    texts = {
        TypicalPriceCategory.CASUAL_MEAL: ngettext(
            "Pays for a meal out", "Pays for %(count)s meals out", count
        ),
        TypicalPriceCategory.MUSEUM: ngettext(
            "Pays for a museum ticket", "Pays for %(count)s museum tickets", count
        ),
        TypicalPriceCategory.BURGER: ngettext(
            "Pays for a Big Mac", "Pays for %(count)s Big Macs", count
        ),
        TypicalPriceCategory.COFFEE: ngettext(
            "Pays for a coffee", "Pays for %(count)s coffees", count
        ),
        TypicalPriceCategory.TRANSIT: ngettext(
            "Pays for a ride", "Pays for %(count)s rides", count
        ),
    }
    text = texts.get(TypicalPriceCategory(buys.category), "")
    return text % {"count": count} if "%" in text else text


def small_coin_text(code: str, value: Decimal) -> tuple[str, str]:
    """What is struck on a coin smaller than one: "50" and the name of the small money."""

    if code == "CNY":
        count = int(value * 10)
        return str(count), ngettext("jiao", "jiao", count)
    count = int(value * 100)
    if code == "GBP":
        return str(count), ngettext("penny", "pence", count)
    if code in {"BRL", "MXN"}:
        return str(count), ngettext("centavo", "centavos", count)
    if code == "CHF":
        return str(count), ngettext("centime", "centimes", count)
    if code == "DKK":
        return str(count), ngettext("øre", "øre", count)
    if code == "AED":
        return str(count), ngettext("fils", "fils", count)
    if code == "INR":
        return str(count), ngettext("paisa", "paise", count)
    if code == "PLN":
        return str(count), ngettext("grosz", "groszy", count)
    if code == "THB":
        return str(count), ngettext("satang", "satang", count)
    if code == "TRY":
        return str(count), ngettext("kuruş", "kuruş", count)
    if code == "UAH":
        return str(count), ngettext("kopiika", "kopiikas", count)
    if code == "CZK":
        return str(count), ngettext("haléř", "haléřů", count)
    return str(count), ngettext("cent", "cents", count)


def _worth_text(worth: Decimal | None, home_code: str) -> str:
    if worth is None:
        return ""
    if worth < _SMALLEST_SHOWN:
        return f"< {group_thousands(str(_SMALLEST_SHOWN))} {home_code}"
    # A small sum is read to its last coin: "0.10", not "0.1".
    figure = money_text(worth, minor_units=2) if worth < 10 else plain_number(worth)
    return f"{figure} {home_code}"


def _rings(place: int, total: int) -> tuple[int, ...]:
    """The largest notes carry all three rings of the rosette, the smallest only the inner one."""

    share = (place + 1) / total
    return (1, 2, 3) if share <= 0.4 else (2, 3) if share <= 0.75 else (3,)


def _piece(
    piece: Piece, *, cash: Cash, home_code: str, place: int, total: int
) -> dict[str, object]:
    small = piece.value < 1
    figure, unit = (
        small_coin_text(cash.code, piece.value) if small else (plain_amount(piece.value), cash.code)
    )
    return {
        "figure": figure,
        "unit": unit,
        "spoken": f"{figure} {unit}",
        "worth": _worth_text(piece.worth, home_code),
        "buys": buys_text(piece.buys),
        "needed": piece.needed,
        "tone": place % 7 + 1,
        "wave": place % _WAVES + 1,
        "rings": _rings(place, total),
    }


def _pieces(
    pieces: Iterable[Piece], *, cash: Cash, home_code: str
) -> tuple[dict[str, object], ...]:
    row = tuple(pieces)
    return tuple(
        _piece(piece, cash=cash, home_code=home_code, place=place, total=len(row))
        for place, piece in enumerate(row)
    )


def _handful_text(wallet: Wallet, cash: Cash) -> str:
    """The same answer as the marks on the notes, in one line of words."""

    parts = []
    for piece in (*wallet.notes, *wallet.coins):
        if piece.needed:
            figure, unit = (
                small_coin_text(cash.code, piece.value)
                if piece.value < 1
                else (plain_amount(piece.value), "")
            )
            what = f"{figure} {unit}".strip()
            parts.append(what if piece.needed == 1 else f"{piece.needed} \u00d7 {what}")
    # A piece never breaks in the middle of a line.
    return " + ".join(part.replace(" ", "\u00a0") for part in parts)


def build_wallet_component(
    wallet: Wallet,
    *,
    cash: Cash,
    there: Currency,
    home: Currency,
    home_cash: Cash | None,
    quote: RateQuote | None,
    units_per_home: Decimal | None,
    place: PricedCity | None,
    asked: Decimal | None,
) -> dict[str, object]:
    same_money = there.code == home.code
    home_code = home.code
    amount = "" if asked is None else bare_amount(asked)
    return {
        "code": there.code,
        "name": local_name(spoken_name(there.code, there.name)),
        "home_code": home_code,
        "home_name": local_name(spoken_name(home.code, home.name)),
        "same_money": same_money,
        "notes": _pieces(wallet.notes, cash=cash, home_code=home_code),
        "coins": _pieces(wallet.coins, cash=cash, home_code=home_code),
        "asked": f"{plain_amount(asked)} {there.code}" if asked is not None else "",
        "handful": _handful_text(wallet, cash) if asked is not None else "",
        "left_over": (
            f"{plain_amount(wallet.left_over)} {there.code}" if wallet.left_over > 0 else ""
        ),
        "own_notes": tuple(
            {
                "mine": f"{plain_amount(value)} {home_code}",
                "theirs": f"{plain_number(value * units_per_home)} {there.code}",
            }
            for value in (home_cash.notes if home_cash else ())
        )
        if units_per_home is not None and not same_money
        else (),
        "remark": cash.remark,
        "sources": cash.sources,
        "checked": date_format(cash.checked, "SHORT_DATE_FORMAT"),
        "place": in_place(place.city.name) if place else "",
        "place_code": place.city.country.iso2 if place else "",
        "place_slug": place.city.slug if place else "",
        "rate_date": date_format(quote.effective_date, "SHORT_DATE_FORMAT") if quote else "",
        "rate_source": rate_sources_text(quote.provider_keys) if quote else "",
        "url": wallet_url(there.code, home_code, amount=amount),
        "picture_url": wallet_url(there.code, home_code, name="wallet_picture"),
        "swap_url": wallet_url(home_code, there.code) if home_cash and not same_money else "",
    }


def build_wallet_picture(component: dict[str, object], country_code: str) -> SharePicture | None:
    """The largest note as the headline and the rest as a list. Without a rate there is no picture."""

    notes = [note for note in component["notes"] if note["worth"]]
    if component["same_money"] or not notes:
        return None
    profile = country_theme_profile(country_code) if country_code else None
    largest, *rest = notes
    return SharePicture(
        kicker=_("The wallet: %(name)s") % {"name": component["name"]},
        title=_("%(note)s is about") % {"note": largest["spoken"]},
        figure=largest["worth"],
        lines=("  \u00b7  ".join(f"{note['figure']} = {note['worth']}" for note in rest[:4]),)
        if rest
        else (),
        footnote=_("Reference rate of %(day)s. Cultural Currency Converter")
        % {"day": component["rate_date"]},
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=component["code"],
    )
