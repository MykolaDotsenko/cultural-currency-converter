from __future__ import annotations

from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from django.conf import settings
from PIL import Image

from apps.countries.share_picture import SharePicture, _column, can_draw, draw_share_picture
from apps.culture.period_photos import PERIOD_PHOTOS

_CARD = SharePicture(
    kicker="Italy, 1965",
    title="Grandmother\u2019s first pay: 80 000 lire",
    figure="\u20ac1030",
    lines=("is about what it buys in today\u2019s shops.",),
    footnote="An estimate. Cultural Currency Converter",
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
    plain = _drawn(_CARD)
    pictured = _drawn(replace(_CARD, photo=path, photo_caption=f"{photo.place}, {photo.dated}"))

    assert plain.getpixel((1190, 300)) != pictured.getpixel((1190, 300))


def test_a_very_long_title_still_fits():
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


def test_long_words_from_a_family_fit_whole():
    story = (
        "Three months of picking berries and helping at the shop, all saved for a sewing machine "
        "that my mother still uses every single winter evening at our home."
    )
    card = replace(
        _CARD,
        title="Grandmother\u2019s first pay from the shop in Tampere, summer: 400 markkaa",
        lines=("is about what it buys in today\u2019s shops.", story),
    )

    for step in range(5):
        rows, _bottom, whole = _column(card, 648, step)
        if whole:
            break
    assert whole
    assert " ".join(row.text for row in rows).endswith(story)


def test_a_word_wider_than_the_card_is_cut_into_lines():
    rows, _bottom, _whole = _column(replace(_CARD, lines=("m" * 160,)), 648, 4)

    pieces = [row for row in rows if set(row.text) == {"m"}]
    assert len(pieces) > 1
    assert sum(len(row.text) for row in pieces) == 160
