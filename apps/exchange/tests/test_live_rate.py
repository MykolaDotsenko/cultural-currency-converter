"""The answer next to the sum: from the kept rate at once, and from the newest one after it."""

import re
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.exchange.domain import DEFAULT_SOURCE_POLICY
from apps.exchange.last_rates import LastRateStore
from apps.exchange.tests.test_last_rates import (  # noqa: F401
    Service,
    _countries,
    _empty_cache,
    _gateway,
    _quote,
)
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401
from apps.exchange.web.live_rate import rate_line
from apps.exchange.web.remembered import LAST_PAIR_COOKIE

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_countries", "_assets")]


@pytest.fixture
def service():
    service = Service(now=timezone.now())
    with patch(
        "apps.exchange.views.build_latest_quote_gateway", side_effect=lambda: _gateway(service)
    ):
        yield service


def _keep(*, hours):
    LastRateStore().keep([_quote("EUR", "JPY", "175", now=timezone.now() - timedelta(hours=hours))])


def _text(response):
    # The no-break space inside a number stays: it is part of what the page says.
    return re.sub(r"[ \n]+", " ", response.content.decode())


def _ask(client, **changes):
    asked = {
        "amount": "100",
        "source_currency": "EUR",
        "source_country": "FI",
        "destination_currency": "JPY",
        "destination_country": "JP",
    }
    return client.get(reverse("live_rate"), asked | changes, HTTP_HX_REQUEST="true")


def test_the_page_opens_with_the_kept_answer_and_asks_no_one(client, service):
    _keep(hours=1)

    text = _text(client.get(reverse("converter")))

    assert "17\u00a0500</span>" in text
    assert "1 EUR = 175 JPY" in text
    assert "100 JPY = 0.57143 EUR" in text
    assert 'hx-trigger="live-rate"' in text
    assert service.asked == []


def test_an_older_rate_is_shown_with_its_day_while_the_page_asks_for_the_newest(client, service):
    _keep(hours=30)

    text = _text(client.get(reverse("converter")))

    assert "17\u00a0500</span>" in text
    assert 'hx-trigger="live-rate, load"' in text
    assert service.asked == []


def test_without_any_kept_rate_the_page_says_that_it_is_looking(client, service):
    text = _text(client.get(reverse("converter")))

    assert "Looking up today" in text
    assert 'hx-trigger="live-rate, load"' in text


def test_a_changed_sum_brings_the_figure_and_the_rate(client, service):
    response = _ask(client, amount="2 500,50")
    text = _text(response)

    assert response["Cache-Control"] == "private, no-store"
    assert "437\u00a0588</span>" in text
    assert 'id="live-answer" hx-swap-oob="true"' in text
    # The answer never asks for itself again: a silent service would make that endless.
    assert 'hx-trigger="live-rate"' in text
    assert "data-live-announcement hidden>437\u00a0588 JPY<" in text


@pytest.mark.parametrize(
    ("amount", "note"),
    [("", None), ("-5", "Enter zero or a positive amount."), ("ten", "Enter an amount such as")],
)
def test_a_sum_that_cannot_be_read_leaves_the_rate_and_no_figure(client, service, amount, note):
    text = _text(_ask(client, amount=amount))

    assert "1 EUR = 175 JPY" in text
    assert ">—</span>" in text
    assert "data-live-announcement" not in text
    assert (note in text) if note else ("qa-live-line__note" not in text)


def test_the_same_currency_needs_no_rate(client, service):
    text = _text(_ask(client, destination_currency="EUR", destination_country="FR"))

    assert "Both sides use the same currency." in text
    assert ">100.00</span>" in text
    assert service.asked == []


def test_a_silent_service_gives_a_reason_or_the_last_rate(client, service):
    service.on = False
    assert "We could not load this rate." in _text(_ask(client))

    _keep(hours=30)
    assert "17\u00a0500</span>" in _text(_ask(client))


def test_unknown_or_retired_money_gives_a_reason(client, service):
    response = _ask(client, source_currency="FIM")

    assert response.status_code == 200
    assert "Choose two currencies that are in use today." in _text(response)
    assert LAST_PAIR_COOKIE not in response.cookies


def test_the_next_visit_opens_with_the_last_pair(client, service):
    # The pair the page opens with is not a choice, so nothing is kept about it.
    assert LAST_PAIR_COOKIE not in _ask(client).cookies

    cookie = _ask(client, destination_currency="IDR", destination_country="ID").cookies
    assert cookie[LAST_PAIR_COOKIE].value == "EUR-FI-IDR-ID"
    assert cookie[LAST_PAIR_COOKIE]["httponly"]

    text = _text(client.get(reverse("converter")))
    assert '<option value="IDR" selected>' in text
    # And the way back to the first pair is a choice like any other.
    assert _ask(client).cookies[LAST_PAIR_COOKIE].value == "EUR-FI-JPY-JP"


@pytest.mark.parametrize("value", ["", "x", "EUR-FI-JPY", "AAA-ZZ-BBB-YY", "<b>-FI-JPY-JP", "---"])
def test_a_spoiled_cookie_changes_nothing(client, service, value):
    client.cookies[LAST_PAIR_COOKIE] = value

    text = _text(client.get(reverse("converter")))

    assert '<option value="EUR" selected>' in text
    assert '<option value="JPY" selected>' in text


def test_turning_the_pair_round_is_remembered_before_any_full_answer(client, service):
    response = client.post(
        reverse("converter"),
        {
            "action": "swap",
            "conversion_active": "0",
            "amount": "100",
            "source_currency": "EUR",
            "source_country": "FI",
            "destination_currency": "JPY",
            "destination_country": "JP",
        },
        HTTP_HX_REQUEST="true",
    )

    assert response.cookies[LAST_PAIR_COOKIE].value == "JPY-JP-EUR-FI"


def test_a_full_answer_and_the_figure_above_it_are_the_same(client, service):
    response = client.get(
        reverse("converter"),
        {
            "convert": "1",
            "amount": "100",
            "source_currency": "EUR",
            "source_country": "FI",
            "destination_currency": "JPY",
            "destination_country": "JP",
        },
    )

    assert _text(response).count("17\u00a0500</span>") == 2


@pytest.mark.parametrize(
    ("rate", "line"),
    [
        ("174.5", "1 EUR = 174.5 JPY"),
        ("0.00573066", "100 EUR = 0.57307 JPY"),
        ("0.000055", "10\u00a0000 EUR = 0.55 JPY"),
        ("20345.678", "1 EUR = 20\u00a0345.7 JPY"),
        ("1", "1 EUR = 1 JPY"),
    ],
)
def test_the_rate_is_written_with_a_sum_worth_something(rate, line):
    quote = _quote("EUR", "JPY", rate)

    assert quote.provider_policy == DEFAULT_SOURCE_POLICY
    assert rate_line("EUR", "JPY", quote.rate) == line


def _start(service):
    with patch(
        "apps.exchange.management.commands.warm_last_rates.load_fx_runtime_config"
    ) as config:
        config.return_value.build_provider.return_value = service
        call_command("warm_last_rates", verbosity=0)


def test_after_the_start_the_first_visitor_finds_an_answer(client, service):
    _start(service)
    assert len(service.asked) == 1

    text = _text(client.get(reverse("converter")))
    assert "Looking up today" not in text
    assert 'hx-trigger="live-rate"' in text


def test_another_start_within_six_hours_has_nothing_to_read(service):
    _start(service)
    every = dict.fromkeys(service.asked[0][1], "2")
    with patch.dict("apps.exchange.tests.test_last_rates.RATES", every):
        _start(service)
        _start(service)

    assert len(service.asked) == 2


def test_a_silent_service_does_not_stop_the_start(client, service):
    service.on = False

    _start(service)

    assert "Looking up today" in _text(client.get(reverse("converter")))


def test_today_and_then_are_the_two_doors_above_the_places(client, service):
    text = _text(client.get(reverse("converter")))

    doors = text.index('class="qa-rate-date"')
    assert doors < text.index('class="qa-workspace__pair"')
    assert re.search(r'value="latest"[^>]*checked[^>]*> ?<span>Today</span>', text)
    assert re.search(r'value="historical"[^>]*> ?<span>Historical rate</span>', text)
    assert "In the past" not in text


def test_each_plate_carries_the_mark_of_its_money(client, service):
    text = _text(client.get(reverse("converter")))

    for side, code in (("source", "EUR"), ("destination", "JPY")):
        mark = text[text.index(f'id="plate-mark-{side}"') :][:400]
        assert f'name="{side}_mark" value="{code}"' in mark
        assert f'data-engraving="{code}"' in mark
        assert "hx-swap-oob" not in mark


def test_a_plate_changes_its_mark_with_its_money_and_not_with_the_sum(client, service):
    shown = {"source_mark": "EUR", "destination_mark": "JPY"}

    assert "plate-mark" not in _text(_ask(client, amount="250", **shown))

    # After a past year the plate still shows the markka, so today brings the euro back.
    back = _text(_ask(client, **(shown | {"source_mark": "FIM"})))
    assert 'name="source_mark" value="EUR"' in back
    # The yen was there all the time, so its plate is left alone.
    assert "plate-mark-destination" not in back

    text = _text(_ask(client, destination_currency="IDR", destination_country="ID", **shown))
    assert 'id="plate-mark-destination" hx-swap-oob="true"' in text
    assert 'name="destination_mark" value="IDR"' in text
    assert "plate-mark-source" not in text


def test_the_full_answer_says_which_marks_stand_still(client, service):
    text = _text(
        client.post(
            reverse("converter"),
            {
                "conversion_active": "0",
                "amount": "100",
                "source_currency": "EUR",
                "source_country": "FI",
                "destination_currency": "JPY",
                "destination_country": "JP",
                "source_mark": "EUR",
                "destination_mark": "USD",
            },
            HTTP_HX_REQUEST="true",
        )
    )

    assert re.search(r'name="source_mark" value="EUR" data-still ?>', text)
    assert re.search(r'name="destination_mark" value="JPY" ?>', text)
