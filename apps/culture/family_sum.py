"""A sum a family remembers, and the few words that belong to it.

The sum itself is ordinary time machine data. The words are personal: they are never stored by us,
never logged and never sent to another service. When someone chooses to share, the words travel
inside a signed link, so whoever holds the link can read them and nobody else can find them.
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.core import signing

from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.time_machine import DIRECTION_THEN, TimeTrip, build_trip, year_range

MAX_WHOSE = 60
MAX_STORY = 160
_TOKEN_SALT = "culture.family-sum:v1"
_MAX_TOKEN_LENGTH = 2400


class FamilySumTokenError(ValueError):
    """Raised when a shared family sum cannot be trusted."""


@dataclass(frozen=True, slots=True)
class FamilyWords:
    whose: str = ""
    story: str = ""

    def __bool__(self) -> bool:
        return bool(self.whose or self.story)


@dataclass(frozen=True, slots=True)
class FamilySum:
    trip: TimeTrip
    words: FamilyWords


def clean_words(text: str, limit: int) -> str:
    """One line of plain text without control or direction-changing characters."""

    kept = "".join(
        " " if character.isspace() else character
        for character in text
        if character.isspace() or unicodedata.category(character) not in {"Cc", "Cf", "Co", "Cs"}
    )
    return " ".join(kept.split())[:limit].rstrip()


def build_family_token(family: FamilySum) -> str:
    trip = family.trip
    payload = [
        trip.country.iso2,
        trip.year,
        f"{trip.amount_then:f}",
        family.words.whose,
        family.words.story,
    ]
    return signing.dumps(payload, salt=_TOKEN_SALT, compress=True)


def load_family_token(token: str) -> FamilySum:
    if not token or len(token) > _MAX_TOKEN_LENGTH:
        raise FamilySumTokenError("The family sum link is missing or too long.")
    try:
        country_code, year, amount, whose, story = signing.loads(token, salt=_TOKEN_SALT)
        country = MONEY_COUNTRIES[country_code]
        first, last = year_range(country_code)
        if not first <= year <= last:
            raise ValueError("The year is no longer covered.")
        trip = build_trip(country, year=year, amount=Decimal(amount), direction=DIRECTION_THEN)
    except (signing.BadSignature, KeyError, TypeError, ValueError, InvalidOperation) as exc:
        raise FamilySumTokenError("The family sum link cannot be read.") from exc
    return FamilySum(
        trip, FamilyWords(clean_words(whose, MAX_WHOSE), clean_words(story, MAX_STORY))
    )


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
