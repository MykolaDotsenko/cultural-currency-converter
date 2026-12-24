from __future__ import annotations

import html
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO

import pytest
from django.core import signing
from django.urls import reverse
from PIL import Image

from apps.countries.place_photos import place_photos
from apps.countries.share_picture import can_draw
from apps.countries.theme_profiles import COUNTRY_THEME_PROFILES
from apps.culture.services import (
    DestinationContext,
    TypicalPriceContext,
    calculate_purchase_equivalent,
)
from apps.exchange.domain import (
    DEFAULT_SOURCE_POLICY,
    ConversionResult,
    RateQuote,
    same_currency_quote,
)
from apps.exchange.places_share_presentation import build_places_picture, build_places_share_card
from apps.exchange.places_share_snapshot import (
    _TOKEN_SALT,
    MAX_TOKEN_LENGTH,
    PlacesShareTokenError,
    PlaceToShare,
    build_places_share_token,
    load_places_share_token,
)
from apps.exchange.tests.test_comparison_web import (
    ComparisonGateway,
    comparison_reference_data,  # noqa: F401
)

NOW = datetime(2026, 12, 20, 8, tzinfo=UTC)


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def _price(category: str, low: str, high: str | None, amount: Decimal, **fields):
    lowest, highest = Decimal(low), Decimal(high) if high else None
    return TypicalPriceContext(
        **{
            "label": category.title(),
            "category": category,
            "city": "Warsaw",
            "city_slug": "warsaw",
            "country_name": "Poland",
            "currency_code": "PLN",
            "currency_minor_units": 2,
            "amount_low": lowest,
            "amount_high": highest,
            "observed_at": date(2026, 10, 1),
            "source_class": "crowdsourced",
            "confidence": "medium",
            "source_name": "Example Statistics · Warsaw",
            "source_url": "https://example.com/warsaw",
            "equivalent": calculate_purchase_equivalent(amount, lowest, highest),
            **fields,
        }
    )


def _place(
    token: str,
    name: str,
    currency: str,
    rate: str,
    prices: tuple[tuple[str, str, str | None], ...] = (),
    *,
    day: date = date(2026, 12, 18),
    **fields,
) -> PlaceToShare:
    output = Decimal("600") * Decimal(rate)
    quote = (
        same_currency_quote("EUR", fetched_at=NOW)
        if currency == "EUR"
        else RateQuote(
            base_currency="EUR",
            quote_currency=currency,
            rate=Decimal(rate),
            requested_date=None,
            effective_date=day,
            fetched_at=NOW,
            provider_policy=DEFAULT_SOURCE_POLICY,
            provider_keys=("ecb",),
            historical=False,
        )
    )
    country, _colon, city = token.partition(":")
    return PlaceToShare(
        token=token,
        name=name,
        minor_units=2,
        conversion=ConversionResult(
            input_amount=Decimal("600"), output_amount=output, quote=quote, stale=False
        ),
        context=DestinationContext(
            country_code=country,
            country_name=name,
            as_of=NOW.date(),
            payment=None,
            prices=tuple(_price(*price, output, **fields) for price in prices),
            city_slug=city,
        ),
    )


POLAND = _place(
    "PL:warsaw",
    "Warsaw, Poland",
    "PLN",
    "4.27",
    (("coffee", "6", "22"), ("other", "50", None), ("transit", "4.40", None)),
)
DENMARK = _place(
    "DK",
    "Denmark",
    "DKK",
    "7.46",
    (("casual_meal", "90", "300"), ("coffee", "30", "60"), ("other", "80", None)),
    day=date(2026, 12, 17),
)
FINLAND = _place(
    "FI", "Finland", "EUR", "1", (("coffee", "3", "5.70"), ("casual_meal", "14", "25"))
)
US = _place("US", "United States", "USD", "1.08")


def _card(*places: PlaceToShare):
    return build_places_share_card(
        load_places_share_token(build_places_share_token(places, source_minor_units=2))
    )


def _repacked(change) -> str:
    payload = signing.loads(
        build_places_share_token([POLAND, DENMARK], source_minor_units=2), salt=_TOKEN_SALT
    )
    change(payload)
    return signing.dumps(payload, salt=_TOKEN_SALT, compress=True)


def test_the_headline_asks_and_never_answers() -> None:
    card = _card(POLAND, DENMARK)

    assert card.question == "600 EUR in Warsaw or Denmark?"
    assert [(place.name, place.amount, place.currency) for place in card.places] == [
        ("Warsaw, Poland", "2562", "PLN"),
        ("Denmark", "4476", "DKK"),
    ]
    assert card.dates_line == "Rates of 17 Dec 2026 to 18 Dec 2026"
    words = f"{card.title} {card.description}".lower()
    assert not re.search(r"cheap|better|best|winner|further|expensive", words)
    assert _card(POLAND, US, FINLAND).question == (
        "600 EUR in Warsaw, the United States or Finland?"
    )


def test_only_purchases_that_two_places_share_are_shown() -> None:
    poland, denmark = _card(POLAND, DENMARK).places

    assert [line.category for line in poland.prices] == ["Coffee"]
    assert poland.prices[0].count == "At least 116"
    assert poland.prices[0].price == "6–22 PLN"
    assert (poland.prices[0].scope, poland.prices[0].observed) == ("Warsaw", "Oct 2026")
    assert denmark.prices[0].count == "About 74–149"

    # Coffee is in all three places, a meal in two of them, so coffee comes first.
    poland, denmark, finland = _card(POLAND, DENMARK, FINLAND).places
    assert [line.category for line in poland.prices] == ["Coffee"]
    assert [line.category for line in denmark.prices] == ["Coffee", "Casual meal"]
    assert finland.rate_line == "The same currency, nothing is exchanged"
    assert (finland.rate_date, finland.providers) == ("", "")


def test_places_without_prices_still_share_their_sums() -> None:
    card = _card(US, DENMARK)

    assert [place.prices for place in card.places] == [(), ()]
    assert card.places[0].amount == "648"


def test_the_link_fits_an_address_line_and_drops_prices_before_it_grows() -> None:
    # Random-looking text does not compress, like the worst real source names and addresses.
    def noisy(token: str, currency: str) -> PlaceToShare:
        text = "".join(
            chr(97 + (index * index * 7 + ord(token[0]) * index) % 26) for index in range(600)
        )
        prices = (("coffee", "1", None), ("casual_meal", "2", None), ("transit", "3", None))
        return _place(
            token,
            token,
            currency,
            "2.5",
            prices,
            source_url=f"https://{token.lower()}.example/{text}",
        )

    places = [noisy("PL", "PLN"), noisy("DK", "DKK"), noisy("JP", "JPY"), noisy("US", "USD")]
    token = build_places_share_token(places, source_minor_units=2)

    assert len(token) <= MAX_TOKEN_LENGTH
    assert len(load_places_share_token(token).places) == 4
    assert len(build_places_share_token([POLAND, DENMARK], source_minor_units=2)) < 1000


def test_one_place_is_not_a_comparison() -> None:
    with pytest.raises(PlacesShareTokenError):
        build_places_share_token([POLAND], source_minor_units=2)


@pytest.mark.parametrize(
    "change",
    [
        lambda payload: payload.update(v=2),
        lambda payload: payload.update(note="Mum pays"),
        lambda payload: payload.pop("sources"),
        lambda payload: payload.update(amount="-1"),
        lambda payload: payload.update(units=9),
        lambda payload: payload["places"].pop(),
        lambda payload: payload["places"].__setitem__(1, payload["places"][0]),
        lambda payload: payload["places"][0].__setitem__(0, "PL:Warsaw!"),
        lambda payload: payload["places"][0].__setitem__(5, "0"),
        lambda payload: payload["places"][0].__setitem__(7, []),
        lambda payload: payload["rows"][0].__setitem__(0, "gold"),
        lambda payload: payload["rows"][0][1].pop(),
        lambda payload: payload["rows"][0][1][0].__setitem__(4, 7),
        lambda payload: payload["rows"][0][1][0].__setitem__(1, "1"),
        lambda payload: payload["sources"][0].__setitem__(1, "javascript:alert(1)"),
    ],
)
def test_a_payload_of_another_shape_is_refused(change) -> None:
    with pytest.raises(PlacesShareTokenError):
        load_places_share_token(_repacked(change))


@pytest.mark.parametrize("route", ["share_places_card", "share_places_card_picture"])
def test_a_changed_or_missing_link_is_not_found(client, db, route) -> None:
    token = build_places_share_token([POLAND, DENMARK], source_minor_units=2)
    middle = len(token) // 2
    changed = token[:middle] + ("A" if token[middle] != "A" else "B") + token[middle + 1 :]

    for value in (changed, "", "x" * (MAX_TOKEN_LENGTH + 1)):
        assert client.get(reverse(route), {"snapshot": value}).status_code == 404


def test_opening_the_page_or_picture_asks_no_provider(client, db, monkeypatch) -> None:
    def no_gateway(*_args, **_kwargs):
        raise AssertionError("A shared comparison must never ask for a rate.")

    monkeypatch.setattr("apps.exchange.views.build_latest_quote_gateway", no_gateway)
    token = build_places_share_token([POLAND, DENMARK], source_minor_units=2)

    page = client.get(reverse("share_places_card"), {"snapshot": token})
    picture = client.get(reverse("share_places_card_picture"), {"snapshot": token})

    assert page.status_code == picture.status_code == 200
    for response in (page, picture):
        assert "no-store" in response["Cache-Control"]
        assert response["X-Robots-Tag"] == "noindex, nofollow"
        assert response["Referrer-Policy"] == "same-origin"
    text = html.unescape(" ".join(page.content.decode().split()))
    assert "600 EUR in Warsaw or Denmark?" in text
    assert "1 EUR = 4.27 PLN" in text
    assert "Example Statistics · Warsaw" in text
    assert 'property="og:image" content="http://testserver/share/places/card.jpg' in text
    with Image.open(BytesIO(picture.content)) as image:
        assert (image.format, image.size) == ("JPEG", (1200, 630))
    assert len(picture.content) < 600_000


@pytest.mark.parametrize("count", [2, 3, 4])
def test_the_picture_holds_long_names_and_sums(client, db, count) -> None:
    long = _place("ID", "Yogyakarta Special Region, Indonesia", "IDR", "19150000")
    token = build_places_share_token([long, DENMARK, FINLAND, US][:count], source_minor_units=2)

    response = client.get(reverse("share_places_card_picture"), {"snapshot": token})

    assert response.status_code == 200


def test_every_photo_credit_can_be_drawn() -> None:
    credits = [
        f"{photo.title}. Photo: {photo.author_line}"
        for code in COUNTRY_THEME_PROFILES
        for photo in place_photos(code)
    ]

    assert credits
    assert [credit for credit in credits if not can_draw(credit)] == []


def test_each_plate_names_its_own_photo() -> None:
    picture = build_places_picture(_card(POLAND, DENMARK))

    assert all("Photo: " in plate.photo_caption for plate in picture.places)
    assert [plate.currency_code for plate in picture.places] == ["PLN", "DKK"]


def _share_link(response) -> str:
    match = re.search(r'href="(/share/places/\?snapshot=[^"]+)"', response.content.decode())
    assert match
    return html.unescape(match[1])


def _hidden_fields(page: str) -> dict[str, list[str]]:
    form = page.split("data-fresh-comparison", 1)[1].split("</form>", 1)[0]
    fields: dict[str, list[str]] = {}
    for tag in re.findall(r"<input[^>]+>", form):
        name, value = re.search(r'name="([^"]+)"', tag), re.search(r'value="([^"]*)"', tag)
        if name and value:
            fields.setdefault(name[1], []).append(html.unescape(value[1]))
    return fields


@pytest.fixture
def rates(monkeypatch):
    gateway = ComparisonGateway()
    monkeypatch.setattr("apps.exchange.views.build_latest_quote_gateway", lambda: gateway)
    return gateway


@pytest.mark.usefixtures("comparison_reference_data")
def test_a_comparison_can_be_shared_and_asked_again_in_one_tap(client, rates) -> None:
    result = client.post(
        reverse("destination_comparison"),
        {
            "amount": "500",
            "source_currency": "EUR",
            "left_destination": "JP:tokyo",
            "right_destination": "NO",
            "duration_days": "9",
            "travelers": "4",
            "units_coffee": "7",
            "units_casual_meal": "1",
            "units_transit": "1",
        },
    )
    link = _share_link(result)
    asked = len(rates.calls)
    page = client.get(link).content.decode()

    assert "500 EUR in Tokyo or Norway?" in page
    assert len(rates.calls) == asked
    fields = _hidden_fields(page)
    # The trip of the sender stays with the sender.
    assert (fields["duration_days"], fields["travelers"]) == (["3"], ["1"])
    fresh = client.post(reverse("destination_comparison"), fields)
    assert fresh.status_code == 200
    assert "500 EUR, side by side" in " ".join(fresh.content.decode().split())
    assert len(rates.calls) > asked


@pytest.mark.usefixtures("comparison_reference_data")
def test_the_same_amount_page_can_be_shared_and_asked_again(client, rates) -> None:
    url = reverse("same_amount_destinations")
    result = client.post(
        url, {"amount": "500", "source_currency": "EUR", "destinations": ["JP:tokyo", "NO", "FI"]}
    )
    page = client.get(_share_link(result)).content.decode()

    assert "500 EUR in Tokyo, Norway or Finland?" in page
    fields = _hidden_fields(page)
    assert fields["destinations"] == ["JP:tokyo", "NO", "FI"]
    assert client.post(url, fields).status_code == 200


@pytest.mark.usefixtures("comparison_reference_data")
def test_one_successful_place_offers_nothing_to_share(client, monkeypatch) -> None:
    gateway = ComparisonGateway(fail_quote="NOK")
    monkeypatch.setattr("apps.exchange.views.build_latest_quote_gateway", lambda: gateway)

    result = client.post(
        reverse("same_amount_destinations"),
        {"amount": "500", "source_currency": "EUR", "destinations": ["JP:tokyo", "NO"]},
    )

    assert result.status_code == 200
    assert "/share/places/" not in result.content.decode()
