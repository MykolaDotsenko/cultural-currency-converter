"""Pages for the moments when something went wrong, and links that must keep working."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.db import connection
from django.test import RequestFactory

from apps.common.country_text import place_label
from apps.common.error_pages import page_not_found, server_error
from apps.common.result_link import RESULT_ANCHOR, result_url

ROOT = Path(django_settings.BASE_DIR)


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("address", "language", "words"),
    [
        ("/nowhere/", "en", "There is nothing at this address."),
        ("/uk/nowhere/", "uk", "За цією адресою нічого немає"),
    ],
)
def test_a_wrong_address_offers_a_way_on_in_the_readers_language(client, address, language, words):
    response = client.get(address)

    body = response.content.decode()
    assert response.status_code == 404
    assert words in body
    assert f'lang="{language}"' in body
    assert 'href="/uk/explore/"' in body if language == "uk" else 'href="/explore/"' in body


def test_a_broken_page_answers_without_the_database():
    request = RequestFactory().get("/")

    def refuse(*_args):
        raise AssertionError("The error page must not read the database.")

    with connection.execute_wrapper(refuse):
        response = server_error(request)

    assert response.status_code == 500
    assert b"Something broke on our side." in response.content


@pytest.mark.django_db
def test_the_not_found_page_can_be_called_directly():
    assert page_not_found(RequestFactory().get("/x/"), Exception()).status_code == 404


def test_the_offline_page_speaks_both_languages(client):
    assert "You are offline." in client.get("/offline/").content.decode()
    ukrainian = client.get("/uk/offline/").content.decode()
    assert "Немає інтернету" in ukrainian
    assert 'lang="uk"' in ukrainian


def test_every_page_with_share_buttons_may_copy_its_link():
    script = (ROOT / "frontend/src/behaviors/share-card.ts").read_text()
    allowed = set(re.findall(r'\["(/[^"]+)", "\w+"\]', script))

    # Each of these pages shows "Copy the link"; the script refuses an address it does not know.
    assert {
        "/riddle/",
        "/enough/",
        "/price-check/",
        "/my-day/",
        "/where/further/",
        "/where/more/",
        "/where/working-time/",
    } <= allowed


def test_a_city_that_is_its_own_country_is_named_once():
    assert place_label("Singapore", "Singapore") == "Singapore"
    assert place_label("Tokyo", "Japan") == "Tokyo, Japan"
    assert place_label("", "Japan") == "Japan"


def test_a_link_to_a_ready_conversion_lands_on_the_answer():
    address = result_url({"convert": "1", "amount": "100"})

    assert address == f"/?convert=1&amount=100#{RESULT_ANCHOR}"
    template = (ROOT / "templates/components/converter/current_panel.html").read_text()
    assert f'id="{RESULT_ANCHOR}"' in template
