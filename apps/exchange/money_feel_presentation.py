from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.common.country_text import in_place
from apps.common.number_text import group_thousands
from apps.common.rate_sources import rate_sources_text
from apps.countries.scene_presentation import city_scene_component, country_scene_component
from apps.countries.share_picture import DEFAULT_INK, SharePicture
from apps.countries.theme_profiles import country_theme_key, country_theme_profile
from apps.culture.price_list import build_price_groups, price_amounts_text
from apps.exchange.city_prices import PricedCity
from apps.exchange.domain import RateQuote
from apps.exchange.head_rule import REVIEW_DRIFT, HeadRule
from apps.exchange.money_feel import Guess, MoneyFeel


def money_feel_url(
    home: str, there: str, *, answers: str = "", name: str = "money_feel", part: str = ""
) -> str:
    query = {"home": home, "there": there}
    if answers:
        query["answers"] = answers
    return f"{reverse(name)}?{urlencode(query)}{part}"


def plain_number(value: Decimal, *, digits: int = 3) -> str:
    """A number as a person would say it: three figures at most, no idle zeros."""

    if value:
        exponent = max(value.adjusted() - digits + 1, -2)
        value = value.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP)
    text = f"{value:f}"
    return group_thousands(text.rstrip("0").rstrip(".") if "." in text else text)


def rule_sentence(rule: HeadRule) -> str:
    """The steps as one instruction: "Drop two zeros, then halve it"."""

    if not rule.steps:
        return _("Read the number as it is")
    text = _(", then ").join(str(step.text) for step in rule.steps)
    return text[0].upper() + text[1:]


def rule_error_text(rule: HeadRule) -> str:
    if rule.error_percent <= 1:
        return _("The answer is within one percent of the rate.")
    text = (
        _("The answer comes out up to %(error_percent)s%% too high.")
        if rule.error > 0
        else _("The answer comes out up to %(error_percent)s%% too low.")
    )
    return text % {"error_percent": rule.error_percent}


def _walk_text(rule: HeadRule, amount: Decimal) -> str:
    return " \u2192 ".join(plain_number(value) for value in rule.walk(amount))


def build_head_rule_component(
    feel: MoneyFeel, *, home_code: str, local_code: str, rate_date: str
) -> dict[str, object]:
    """The rule and its anchors, for the page, the offline copy and the picture."""

    rule = feel.rule
    example = feel.anchors[-1] if feel.anchors else None
    return {
        "home_code": home_code,
        "local_code": local_code,
        "rate_date": rate_date,
        "same_money": home_code == local_code,
        "sentence": rule_sentence(rule) if rule else "",
        "error": rule_error_text(rule) if rule else "",
        "example": (
            {
                "walk": _walk_text(rule, example.local),
                "local": f"{plain_number(example.local)} {local_code}",
                "home": f"{plain_number(rule.walk(example.local)[-1], digits=2)} {home_code}",
            }
            if rule and example
            else None
        ),
        "back_sentence": rule_sentence(feel.back_rule) if feel.back_rule else "",
        "drift": f"{REVIEW_DRIFT * 100:.0f}%",
        "anchors": [
            {
                "name": anchor.name,
                "local": f"{plain_number(anchor.local)} {local_code}",
                "home": ""
                if anchor.home is None or home_code == local_code
                else f"{plain_number(anchor.home, digits=2)} {home_code}",
            }
            for anchor in feel.anchors
        ],
    }


def _question(
    guess: Guess, number: int, total: int, *, home: PricedCity, there: PricedCity, answers: str
) -> dict[str, object]:
    given, asked = (
        (there.currency.code, home.currency.code)
        if guess.to_home
        else (home.currency.code, there.currency.code)
    )
    return {
        "number": number,
        "total": total,
        "prompt": guess.prompt,
        "amount": f"{plain_number(guess.amount)} {given}",
        "asked": asked,
        "options": [
            {
                "text": f"{plain_number(option)} {asked}",
                "url": money_feel_url(
                    home.token, there.token, answers=f"{answers}{index}", part="#practice"
                ),
            }
            for index, option in enumerate(guess.options)
        ],
    }


def _feedback(
    guess: Guess, choice: int, feel: MoneyFeel, *, home: PricedCity, there: PricedCity
) -> dict[str, object]:
    right = choice == guess.right
    asked = home.currency.code if guess.to_home else there.currency.code
    given = there.currency.code if guess.to_home else home.currency.code
    if right:
        verdict = _("Yes.")
    elif guess.options[choice] > guess.answer:
        verdict = _("Less than that.")
    else:
        verdict = _("More than that.")
    rule = feel.rule if guess.to_home else feel.back_rule
    price = guess.price
    return {
        "right": right,
        "verdict": verdict,
        "answer": (
            _("%(plain_number)s %(given)s is about %(plain_number_2)s %(asked)s.")
            % {
                "plain_number": plain_number(guess.amount),
                "given": given,
                "plain_number_2": plain_number(guess.options[guess.right]),
                "asked": asked,
            }
        ),
        "how": f"{rule_sentence(rule)}: {_walk_text(rule, guess.amount)}." if rule else "",
        "seen": (
            _("Prices seen %(name)s: %(price_amounts_text)s %(currency_code)s.")
            % {
                "name": in_place(there.city.name),
                "price_amounts_text": price_amounts_text(price),
                "currency_code": price.currency_code,
            }
            if price
            else ""
        ),
    }


def build_money_feel_component(
    feel: MoneyFeel,
    *,
    home: PricedCity,
    there: PricedCity,
    quote: RateQuote | None,
    answers: str,
) -> dict[str, object]:
    total = len(feel.guesses)
    given = [int(answer) for answer in answers[:total]]
    kept = "".join(map(str, given))
    right = sum(choice == guess.right for choice, guess in zip(given, feel.guesses, strict=False))
    country = there.city.country
    return {
        "home": {"token": home.token, "name": home.city.name, "code": home.currency.code},
        "there": {
            "token": there.token,
            "name": there.city.name,
            "code": there.currency.code,
            "currency_name": there.currency.name,
            "country_code": country.iso2,
            "city_slug": there.city.slug,
        },
        "theme": country_theme_key(country.iso2),
        "scene": city_scene_component(country.iso2, there.city.slug)
        or country_scene_component(country.iso2),
        "rule": build_head_rule_component(
            feel,
            home_code=home.currency.code,
            local_code=there.currency.code,
            rate_date=date_format(quote.effective_date, "SHORT_DATE_FORMAT") if quote else "",
        ),
        "rate_source": rate_sources_text(quote.provider_keys) if quote else "",
        "question": _question(
            feel.guesses[len(given)], len(given) + 1, total, home=home, there=there, answers=kept
        )
        if len(given) < total
        else None,
        "feedback": _feedback(feel.guesses[len(given) - 1], given[-1], feel, home=home, there=there)
        if given
        else None,
        "finished": bool(total) and len(given) == total,
        "score": _("%(right)s of %(total)s") % {"right": right, "total": total},
        "all_right": right == total,
        "url": money_feel_url(home.token, there.token),
        "practice_url": money_feel_url(home.token, there.token, part="#practice"),
        "picture_url": money_feel_url(home.token, there.token, name="money_feel_picture"),
        "swap_url": money_feel_url(there.token, home.token),
        "price_groups": build_price_groups([anchor.price for anchor in feel.anchors]),
    }


def build_money_feel_picture(component: dict[str, object], country_code: str) -> SharePicture:
    rule, there = component["rule"], component["there"]
    profile = country_theme_profile(country_code)
    anchors: Sequence[dict[str, str]] = rule["anchors"]
    prices = ", ".join(f"{anchor['name']} {anchor['local']}" for anchor in anchors)
    example = rule["example"]
    return SharePicture(
        kicker=_("Reading prices %(there)s") % {"there": in_place(there["name"])},
        title=f"{rule['sentence']}." if rule["sentence"] else _("Three prices to remember"),
        figure=_("%(example)s is about %(example_2)s")
        % {"example": example["local"], "example_2": example["home"]}
        if example
        else anchors[0]["local"],
        lines=(
            _("To remember: %(prices)s.") % {"prices": prices},
            *((rule["error"],) if rule["error"] else ()),
        ),
        footnote=(
            _(
                "A rule for the head, not an exact rate. Based on %(rule)s. Cultural Currency Converter"
            )
            % {"rule": rule["rate_date"]}
            if rule["rate_date"]
            else _("Prices as we saw them. Cultural Currency Converter")
        ),
        ink=profile.note_hex if profile else DEFAULT_INK,
        currency_code=there["code"],
    )
