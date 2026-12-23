from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from django.conf import settings
from PIL import Image

from apps.countries.share_picture import SharePicture, can_draw, draw_share_picture
from apps.culture.period_photos import PERIOD_PHOTOS

_CARD = SharePicture(
    kicker="Italy, 1965",
    title="Grandmother\u2019s first pay: 80 000 lire",
    figure="\u20ac1030",
    lines=("is about what it buys in today\u2019s shops.",),
    footnote="An estimate. Cultural Currency",
    ink="#3d2418",
    currency_code="EUR",
)


def _drawn(card: SharePicture) -> Image.Image:
    body = draw_share_picture(card)
    # Messengers skip previews that are too heavy.
    assert len(body) < 300_000
    return Image.open(BytesIO(body))


def test_a_card_is_a_light_picture_of_the_size_messengers_expect():
    image = _drawn(_CARD)

    assert image.format == "JPEG"
    assert image.size == (1200, 630)


def test_a_photograph_fills_the_right_side():
    photo = PERIOD_PHOTOS[0]
    path = Path(settings.BASE_DIR) / "static" / photo.static_path(1200)
    from dataclasses import replace

    plain = _drawn(_CARD)
    pictured = _drawn(replace(_CARD, photo=path, photo_caption=f"{photo.place}, {photo.dated}"))

    assert plain.getpixel((1190, 300)) != pictured.getpixel((1190, 300))


def test_a_very_long_title_still_fits():
    from dataclasses import replace

    _drawn(replace(_CARD, title="A long memory of the family " * 12))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Grandmother\u2019s first pay", True),
        ("\u041f\u0435\u0440\u0448\u0430 \u0437\u0430\u0440\u043f\u043b\u0430\u0442\u0430", True),
        ("", True),
        ("\u7956\u6bcd\u306e\u7d66\u6599", False),
        ("Pay \U0001f600", False),
    ],
)
def test_letters_the_fonts_lack_are_noticed(text, expected):
    assert can_draw(text) is expected
