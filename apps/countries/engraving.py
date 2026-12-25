"""An engraved rosette for each currency, drawn from its ISO code.

Banknotes carry fine geometric line work that is hard to copy. These rosettes borrow that craft,
not any real design: the shape comes only from the letters of the code, so every currency has its
own and none of them imitates an actual note.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from math import cos, pi, sin

VIEW_RADIUS = 1000


@dataclass(frozen=True, slots=True)
class EngravedRing:
    """One closed curve, repeated at even angles until the lines weave.

    Every lobe of the curve is the same, so the whole ring is also one petal in ``petals`` turns.
    """

    path: str
    angles: tuple[str, ...]
    petal: str
    petals: int


@dataclass(frozen=True, slots=True)
class CurrencyEngraving:
    code: str
    rings: tuple[EngravedRing, ...]


# Outer radius, how many times the curve repeats and how many lobes it may have.
_RINGS = (
    (980, 20, (7, 8, 9, 10, 11)),
    (655, 18, (5, 6, 7, 8, 9)),
    (350, 14, (3, 4, 5, 6, 7)),
)
_STEPS_IN_A_LOBE = 10


@lru_cache(maxsize=256)
def currency_engraving(code: str) -> CurrencyEngraving:
    normalized = code.strip().upper()
    if not (len(normalized) == 3 and normalized.isascii() and normalized.isalpha()):
        raise ValueError("A currency engraving needs a three-letter currency code.")

    seed = sha256(normalized.encode()).digest()
    rings = []
    for index, (radius, copies, lobe_choices) in enumerate(_RINGS):
        lobes = lobe_choices[seed[index] % len(lobe_choices)]
        depth = 0.13 + (seed[index + 8] % 12) / 100
        ripple = (seed[index + 16] % 5) / 100
        step = 360 / (lobes * copies)
        path = _lobed_curve(radius, lobes, depth, ripple)
        rings.append(
            EngravedRing(
                path=path,
                angles=tuple(f"{step * copy:.2f}" for copy in range(copies)),
                petal="q".join(path.split("q")[: _STEPS_IN_A_LOBE + 1]),
                petals=lobes * copies,
            )
        )
    return CurrencyEngraving(code=normalized, rings=tuple(rings))


def _lobed_curve(radius: int, lobes: int, depth: float, ripple: float) -> str:
    """A smooth closed curve, written with relative steps to keep the page small."""

    count = lobes * _STEPS_IN_A_LOBE
    points = []
    for index in range(count):
        angle = 2 * pi * index / count
        wave = depth * (cos(lobes * angle) - 1) + ripple * (cos(3 * lobes * angle) - 1)
        reach = radius * (1 + wave)
        points.append((reach * cos(angle), reach * sin(angle)))

    # Each point pulls a curve that passes through the midpoints beside it.
    middles = [
        (round((x + points[index - 1][0]) / 2), round((y + points[index - 1][1]) / 2))
        for index, (x, y) in enumerate(points)
    ]
    x, y = middles[0]
    steps = [f"M{x} {y}"]
    for index, (control_x, control_y) in enumerate(points):
        next_x, next_y = middles[(index + 1) % count]
        steps.append(f"q{round(control_x) - x} {round(control_y) - y} {next_x - x} {next_y - y}")
        x, y = next_x, next_y
    return "".join(steps) + "z"
