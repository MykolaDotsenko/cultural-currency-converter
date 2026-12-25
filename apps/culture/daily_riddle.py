"""One riddle a day: what a sum of another country and year was worth, in five guesses.

Everyone gets the same riddle on the same day. The answer comes from the yearly price records of
the time machine. Guesses travel in the address of the page and are stored nowhere on the server.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from apps.culture.time_machine import (
    DIRECTION_NOW,
    DIRECTION_THEN,
    TimeTrip,
    build_trip,
    daily_trip,
)

FIRST_DAY = date(2026, 12, 1)
MAX_TRIES = 5
# The answer is an estimate from a price index, so nobody has to name it to the coin.
HIT_WITHIN = Decimal("0.10")


class Closeness(StrEnum):
    HIT = "hit"
    CLOSE = "close"
    WARM = "warm"
    FAR = "far"


_WITHIN_TIMES = ((Decimal("1.25"), Closeness.CLOSE), (Decimal(2), Closeness.WARM))


@dataclass(frozen=True, slots=True)
class Riddle:
    day: date
    # On even days a sum of that year is brought to today, on odd days a sum of today goes back.
    trip: TimeTrip

    @property
    def asks_for_today(self) -> bool:
        return self.trip.direction == DIRECTION_THEN

    @property
    def given(self) -> Decimal:
        return self.trip.amount_then if self.asks_for_today else self.trip.amount_now

    @property
    def answer(self) -> Decimal:
        return self.trip.amount_now if self.asks_for_today else self.trip.amount_then


@dataclass(frozen=True, slots=True)
class Try:
    amount: Decimal
    closeness: Closeness
    too_low: bool


def riddle_of(day: date) -> Riddle:
    question = daily_trip(day)
    if day.toordinal() % 2 == 0:
        amount, direction = question.amount, DIRECTION_THEN
    else:
        # A week's small shopping: enough money to have a price in any of these years.
        amount, direction = Decimal(question.country.current_era.sample_amount * 5), DIRECTION_NOW
    while True:
        riddle = Riddle(
            day,
            build_trip(question.country, year=question.year, amount=amount, direction=direction),
        )
        # Telling 90 cents from 95 is luck, not a feel for money.
        if riddle.answer >= 2:
            return riddle
        amount *= 10


def judge(guess: Decimal, answer: Decimal) -> Try:
    if abs(guess - answer) <= answer * HIT_WITHIN:
        return Try(guess, Closeness.HIT, guess < answer)
    times = max(guess / answer, answer / guess)
    closeness = next((name for limit, name in _WITHIN_TIMES if times <= limit), Closeness.FAR)
    return Try(guess, closeness, guess < answer)


def play(riddle: Riddle, guesses: tuple[Decimal, ...]) -> tuple[Try, ...]:
    """The guesses that count: none after the right one and none after the last."""

    tries: list[Try] = []
    for guess in guesses[:MAX_TRIES]:
        tries.append(judge(guess, riddle.answer))
        if tries[-1].closeness is Closeness.HIT:
            break
    return tuple(tries)
