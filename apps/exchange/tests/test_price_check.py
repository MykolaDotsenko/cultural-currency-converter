from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.countries.models import Country
from apps.culture.models import TypicalPrice, TypicalPriceCategory
from apps.culture.services import PurchaseEquivalent, TypicalPriceContext
from apps.exchange.ai_quota import AIQuotaRefusal
from apps.exchange.camera import (
    CameraAmountCandidate,
    CameraCandidateKind,
    CameraConfidence,
    CameraExtraction,
    CameraNoAmountFound,
)
from apps.exchange.camera_service import CameraProviderUnavailable, CameraScanDelivery
from apps.exchange.price_check import (
    CHECK_ITEMS,
    ITEMS_BY_KEY,
    PriceCheckError,
    PriceStanding,
    check_price,
)
from apps.exchange.price_check_presentation import STANDING_WORDS
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    page,
    priced_places,
)


def _price(category: str, low: str, high: str | None = None) -> TypicalPriceContext:
    return TypicalPriceContext(
        label=category,
        category=category,
        city="Tokyo",
        country_name="Japan",
        currency_code="JPY",
        currency_minor_units=0,
        amount_low=Decimal(low),
        amount_high=Decimal(high) if high else None,
        observed_at=date(2026, 12, 1),
        source_class="official",
        confidence="high",
        source_name="Example",
        source_url="https://example.com/",
        equivalent=PurchaseEquivalent(Decimal(1), Decimal(1), ""),
        city_slug="tokyo",
    )


def _standing(paid: str, low: str, high: str | None = None, *, item="meal", count=1):
    chosen = ITEMS_BY_KEY[item]
    return check_price(
        Decimal(paid), item=chosen, count=count, price=_price(chosen.category, low, high)
    ).standing


@pytest.mark.parametrize(
    ("paid", "expected"),
    [
        ("899", PriceStanding.BELOW),
        ("900", PriceStanding.WITHIN),
        ("1500", PriceStanding.WITHIN),
        ("1501", PriceStanding.ABOVE),
    ],
)
def test_the_ends_of_a_range_belong_to_it(paid, expected):
    assert _standing(paid, "900", "1500") is expected


def test_a_very_wide_range_only_answers_for_prices_outside_it():
    # Three times apart is where a range stops telling much about the prices inside it.
    assert _standing("500", "300", "900") is PriceStanding.TOO_WIDE
    assert _standing("500", "301", "900") is PriceStanding.WITHIN
    assert _standing("901", "300", "900") is PriceStanding.ABOVE
    assert _standing("299", "300", "900") is PriceStanding.BELOW


@pytest.mark.parametrize(
    ("paid", "expected"),
    [
        ("90", PriceStanding.LESS),
        ("91", PriceStanding.SAME),
        ("110", PriceStanding.SAME),
        ("111", PriceStanding.MORE),
    ],
)
def test_one_checked_price_is_never_called_a_range(paid, expected):
    assert _standing(paid, "100", item="taxi") is expected
    # The two prices of one museum are its seasons, not what museums usually cost.
    assert _standing(paid, "100", "100.5", item="museum") is expected


def test_a_bill_for_several_is_compared_by_one():
    assert _standing("3000", "900", "1500", count=3) is PriceStanding.WITHIN
    check = check_price(
        Decimal(6000),
        item=ITEMS_BY_KEY["meal"],
        count=3,
        price=_price("casual_meal", "900", "1500"),
    )
    assert (check.each, check.gap) == (Decimal(2000), Decimal(500))


def test_what_cannot_be_compared_is_refused():
    meal = ITEMS_BY_KEY["meal"]
    assert check_price(Decimal(1), item=meal, count=1, price=None).standing is (
        PriceStanding.NO_PRICE
    )
    for paid, count, price in (
        ("0", 1, None),
        ("1", 0, None),
        ("1", 21, None),
        ("1", 1, _price("coffee", "1", "2")),
    ):
        with pytest.raises(PriceCheckError):
            check_price(Decimal(paid), item=meal, count=count, price=price)


def test_every_thing_and_every_answer_has_its_words():
    assert {item.category for item in CHECK_ITEMS} == set(TypicalPriceCategory.values) - {"other"}
    assert set(STANDING_WORDS) == set(PriceStanding)
    text = " ".join(map(str, STANDING_WORDS.values())).lower()
    assert not {"overpriced", "scam", "tourist", "fair", "expensive", "cheap"} & set(text.split())


def test_the_page_opens_without_a_price_and_without_a_complaint(page):  # noqa: F811
    response, text = page("price_check", there="JP")
    assert response.status_code == 200
    assert "Is this a usual price?" in text
    assert "Enter the price" not in text
    assert response.context["currency_code"] == "JPY"


def test_a_price_is_named_before_it_is_compared(page):  # noqa: F811
    response, text = page("price_check", there="JP", amount="2500", home="EUR")
    assert response.status_code == 200
    assert "check" not in response.context
    assert "Now say what this price is for." in text
    assert "One step left: choose what this price is for." in text
    assert "HX-Reswap" not in response.headers


def test_a_price_without_a_thing_leads_the_eye_to_the_choice(client, priced_places, _assets):  # noqa: F811
    # On a phone the choice stood below the button, so pressing it seemed to do nothing.
    query = {"there": "JP", "amount": "2500", "home": "EUR"}
    waiting = client.get(reverse("price_check"), query, HTTP_HX_REQUEST="true")
    assert waiting.headers["HX-Reswap"] == "outerHTML show:#price-check-items:top"
    assert 'id="price-check-items"' in waiting.content.decode()

    answered = client.get(reverse("price_check"), {**query, "item": "meal"}, HTTP_HX_REQUEST="true")
    assert "HX-Reswap" not in answered.headers


def test_the_answer_shows_the_price_its_range_and_the_source(page):  # noqa: F811
    response, text = page("price_check", there="JP", amount="2500", home="EUR", item="meal")
    check = response.context["check"]
    assert check["standing"] == "above"
    assert "2500 JPY for a meal in Tokyo" in text
    assert "A meal in Tokyo usually costs 800\u20132000 JPY. This one is 500 JPY above" in text
    assert check["at_home"].endswith(" EUR")
    assert "https://example.com/prices" in text


def test_another_kind_of_thing_needs_no_new_price(page):  # noqa: F811
    query = {"there": "JP", "amount": "500", "home": "EUR"}
    first, _ = page("price_check", **query, item="meal")
    second, _ = page("price_check", **query, item="coffee")
    assert first.context["check"]["standing"] == "below"
    # Coffee in this city is 300 to 900 yen: too wide to say more about a price inside it.
    assert second.context["check"]["standing"] == "too_wide"


def test_a_missing_price_is_said_and_nothing_is_guessed(page):  # noqa: F811
    response, text = page("price_check", there="JP", amount="500", home="EUR", item="night")
    assert response.context["check"]["standing"] == "no_price"
    assert "We have no checked price for a hotel night in Tokyo, so we do not guess." in text
    # What is known there stands open under the answer, not behind a click.
    assert "What we know here" in text
    assert "All the prices we checked" not in text
    assert response.context["elsewhere"] == []


def test_a_missing_price_gets_a_yardstick_from_other_cities(page):  # noqa: F811
    page("price_check")
    TypicalPrice.objects.filter(country__iso2="JP", category="casual_meal").delete()
    response, text = page("price_check", there="JP", amount="2500", home="EUR", item="meal")

    assert response.context["check"]["standing"] == "no_price"
    rows = response.context["elsewhere"]
    assert [row["place"] for row in rows] == ["Helsinki, Finland", "Warsaw, Poland"]
    assert rows[0]["about"].endswith(" JPY")
    assert rows[0]["text"].endswith(" EUR")
    assert "so this is a yardstick and not a price for Tokyo." in text


def test_a_national_yardstick_is_named_after_its_country(page):  # noqa: F811
    page("price_check")
    TypicalPrice.objects.filter(country__iso2="JP", category="casual_meal").delete()
    TypicalPrice.objects.filter(country__iso2="FI", category="casual_meal").update(
        city_ref=None, city=""
    )
    response, _ = page("price_check", there="JP", amount="2500", home="EUR", item="meal")
    assert response.context["elsewhere"][0]["place"] == "Finland"


def test_a_yardstick_without_a_rate_stays_in_its_own_money(page):  # noqa: F811
    page("price_check")
    TypicalPrice.objects.filter(country__iso2="JP", category="casual_meal").delete()
    response, _ = page(
        "price_check", failing="EUR", there="JP", amount="2500", home="EUR", item="meal"
    )
    assert response.context["elsewhere"][0]["about"] == ""


def test_another_museum_is_no_yardstick(page):  # noqa: F811
    response, _ = page("price_check", there="JP", amount="2500", home="EUR", item="museum")
    assert response.context["elsewhere"] == []


def test_known_things_come_first_and_the_rest_is_one_line(page):  # noqa: F811
    response, text = page("price_check", there="JP")
    known = {item["key"] for item in response.context["items"]}
    missing = {item["key"] for item in response.context["missing_items"]}
    assert "meal" in known
    assert "night" in missing
    assert not known & missing
    assert f"{len(missing)} things without a checked price here" in text
    assert not response.context["missing_is_chosen"]
    # The chosen thing is never hidden.
    chosen, _ = page("price_check", there="JP", amount="500", home="EUR", item="night")
    assert chosen.context["missing_is_chosen"]


def test_a_national_price_is_labelled_as_one(page):  # noqa: F811
    page("price_check")
    japan = Country.objects.get(iso2="JP")
    row = TypicalPrice.objects.filter(country=japan, category="casual_meal").get()
    row.pk, row.city_ref, row.city, row.category = None, None, "", "museum"
    row.unit, row.label, row.amount_high = "ticket", "Museum ticket", None
    row.save()
    response, text = page("price_check", there="JP", amount="500", home="EUR", item="museum")
    assert response.context["check"]["is_national"]
    assert "This price is for the whole of Japan" in text


def test_an_old_price_is_not_used(page):  # noqa: F811
    page("price_check")
    TypicalPrice.objects.filter(country__iso2="JP", category="casual_meal").update(
        observed_at=timezone.localdate() - timedelta(days=800)
    )
    response, _ = page("price_check", there="JP", amount="500", home="EUR", item="meal")
    assert response.context["check"]["standing"] == "no_price"


def test_without_a_rate_the_answer_stays(page):  # noqa: F811
    response, _ = page(
        "price_check", failing="EUR", there="JP", amount="2500", home="EUR", item="meal"
    )
    assert response.context["check"]["standing"] == "above"
    assert response.context["check"]["at_home"] == ""


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ({"amount": "", "item": "meal"}, "Enter the price."),
        ({"amount": "0", "item": "meal"}, "Enter more than zero."),
        ({"amount": "12.5", "item": "meal"}, "This currency supports at most 0"),
        ({"amount": "12", "item": "castle"}, "castle"),
        ({"amount": "12", "item": "meal", "count": "99"}, "99"),
    ],
)
def test_a_mistake_is_named_and_gives_no_answer(page, query, message):  # noqa: F811
    response, text = page("price_check", there="JP", home="EUR", **query)
    assert response.status_code == 422
    assert "check" not in response.context
    assert message in text


def test_a_link_with_the_thing_alone_opens_without_a_complaint(page):  # noqa: F811
    response, text = page("price_check", there="JP", item="coffee")

    assert response.status_code == 200
    assert "Enter the price." not in text
    assert [item["key"] for item in response.context["items"] if item["is_chosen"]] == ["coffee"]


def test_the_short_answer_is_only_a_fragment(page, client):  # noqa: F811
    query = {"there": "JP", "amount": "2500", "home": "EUR", "item": "meal"}
    page("price_check", **query)
    short = client.get(
        reverse("price_check"), query | {"view": "short"}, headers={"HX-Request": "true"}
    ).content.decode()
    assert short.lstrip().startswith("<div")
    assert "Above the usual range" in short


# --- The photo step ---------------------------------------------------------------------------


def _photo() -> SimpleUploadedFile:
    output = BytesIO()
    Image.new("RGB", (60, 40), "white").save(output, format="PNG")
    return SimpleUploadedFile("tag.png", output.getvalue(), content_type="image/png")


def _found(*amounts: tuple[str, str]) -> CameraScanDelivery:
    return CameraScanDelivery(
        extraction=CameraExtraction(
            candidates=tuple(
                CameraAmountCandidate(
                    amount=Decimal(amount),
                    currency_code=code,
                    kind=CameraCandidateKind.LINE_ITEM,
                    confidence=CameraConfidence.HIGH,
                )
                for amount, code in amounts
            ),
            provider_model="fake",
        ),
        image_width=60,
        image_height=40,
    )


@pytest.fixture
def photo(client, monkeypatch, priced_places, settings):  # noqa: F811
    settings.AI_CAMERA_EXTRACTION_ENABLED = True

    def _photo_step(outcome):
        service = Mock()
        service.scan.side_effect = [outcome]
        monkeypatch.setattr(
            "apps.exchange.web.price_check.build_camera_extraction_service", lambda: service
        )
        response = client.post(
            reverse("price_check_photo"), {"there": "JP:tokyo", "home": "EUR", "image": _photo()}
        )
        return response, " ".join(response.content.decode().split())

    return _photo_step


def test_a_photo_only_offers_amounts_to_confirm(photo, page):  # noqa: F811
    # Dollars are not the money of Tokyo, half a yen does not exist, and a repeat is one choice.
    response, _ = photo(
        _found(("1200", "JPY"), ("450", ""), ("30", "USD"), ("10.5", "JPY"), ("450.0", "JPY"))
    )
    assert response.status_code == 302
    query = parse_qs(urlsplit(response["Location"]).query)
    assert (query["amount"], query["read"]) == (["1200"], ["1200_450"])
    # The person has not confirmed anything yet, so there is no comparison.
    assert "item" not in query

    confirm, text = page("price_check", **{name: values[0] for name, values in query.items()})
    assert "check" not in confirm.context
    assert [amount["text"] for amount in confirm.context["read_amounts"]] == [
        "1200 JPY",
        "450 JPY",
    ]
    assert "Is this the price?" in text


def test_a_photo_in_other_money_is_not_compared(photo):
    response, text = photo(_found(("30", "USD")))
    assert response.status_code == 422
    assert "The photo shows no price in JPY, the money in Tokyo." in text


@pytest.mark.parametrize(
    ("outcome", "status", "message"),
    [
        (CameraProviderUnavailable("down"), 503, "Photos cannot be read right now."),
        (CameraNoAmountFound("No monetary amounts were found in this image."), 422, "No monetary"),
    ],
)
def test_a_failed_photo_leaves_the_typed_price(photo, page, outcome, status, message):  # noqa: F811
    response, text = photo(outcome)
    assert response.status_code == status
    assert message in text
    assert 'id="price-check-form"' in text
    typed, _ = page("price_check", there="JP", amount="2500", home="EUR", item="meal")
    assert typed.context["check"]["standing"] == "above"


def test_too_many_photos_are_refused_before_the_provider(photo, monkeypatch):
    refusal = AIQuotaRefusal(429, 120, "You have reached the limit for now.", "Try again later.")
    monkeypatch.setattr("apps.exchange.web.photo_scan.consume_ai_quota", lambda *_: refusal)
    response, text = photo(_found(("1200", "JPY")))
    assert response.status_code == 429
    assert response["Retry-After"] == "120"
    assert "You can type the price instead." in text


def test_a_missing_file_costs_no_photo_and_no_quota(client, priced_places, settings):  # noqa: F811
    settings.AI_CAMERA_EXTRACTION_ENABLED = True
    response = client.post(reverse("price_check_photo"), {"there": "JP:tokyo", "home": "EUR"})
    assert response.status_code == 422
    assert b"Choose a photo first." in response.content


def test_without_the_camera_the_page_asks_only_for_a_typed_price(page, client, settings):  # noqa: F811
    settings.AI_CAMERA_EXTRACTION_ENABLED = False
    _, text = page("price_check")
    assert "data-price-photo" not in text
    assert client.get(reverse("price_check_photo")).status_code == 302
    assert client.post(reverse("price_check_photo"), {"image": _photo()}).status_code == 302


def test_amounts_in_a_broken_address_are_ignored(page):  # noqa: F811
    response, _ = page(
        "price_check", there="JP", amount="1200", home="EUR", read="1200_<b>_-5_abc_9e9"
    )
    assert [amount["text"] for amount in response.context["read_amounts"]] == ["1200 JPY"]
