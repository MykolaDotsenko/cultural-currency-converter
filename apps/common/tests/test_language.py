import re

import pytest
from django.urls import reverse
from django.utils.translation import override

from apps.common.data_text import marked_text
from apps.common.language import LANGUAGE_COOKIE, address_in, split_language
from apps.common.middleware import safe_access_path

pytestmark = pytest.mark.django_db

OPENED = {"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none"}
FOLLOWED = {"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "same-origin"}


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def test_the_language_is_the_first_part_of_the_address():
    assert reverse("explore") == "/explore/"
    with override("uk"):
        assert reverse("explore") == "/uk/explore/"
        # Programs read one address whatever the reader's language is.
        assert reverse("api_v1_root") == "/api/v1/"
        assert reverse("service_worker") == "/service-worker.js"


@pytest.mark.parametrize(
    ("address", "language", "expected"),
    [
        ("/", "uk", "/uk/"),
        ("/uk/", "en", "/"),
        ("/uk/", "uk", "/uk/"),
        ("/enough/?there=JP:tokyo&days=3", "uk", "/uk/enough/?there=JP:tokyo&days=3"),
        ("/uk/enough/?there=JP:tokyo", "en", "/enough/?there=JP:tokyo"),
        ("/ukulele/", "uk", "/uk/ukulele/"),
    ],
)
def test_a_page_keeps_its_answer_in_another_language(address, language, expected):
    assert address_in(address, language) == expected


def test_only_a_whole_first_part_is_a_language():
    assert split_language("/uk/city/") == ("uk", "/city/")
    assert split_language("/ukraine/") == ("en", "/ukraine/")


def test_a_page_offers_itself_in_the_other_language(client):
    english = client.get("/enough/", {"days": "3"}).content.decode()
    assert '<html lang="en"' in english
    assert re.search(r'href="/uk/enough/\?days=3"\s+hreflang="uk"\s+lang="uk"', english)

    ukrainian = client.get("/uk/enough/", {"days": "3"}).content.decode()
    assert '<html lang="uk"' in ukrainian
    assert re.search(r'href="/enough/\?days=3"\s+hreflang="en"\s+lang="en"', ukrainian)


def test_search_engines_learn_every_language_of_a_page(client):
    for path in ("/explore/", "/uk/explore/"):
        text = client.get(path).content.decode()
        assert f'<link rel="canonical" href="http://testserver{path}">' in text
        for code, address in (("en", ""), ("uk", "/uk"), ("x-default", "")):
            link = f'hreflang="{code}" href="http://testserver{address}/explore/">'
            assert link in text


def test_the_start_page_opens_in_the_language_read_last(client):
    assert client.get("/uk/explore/", headers=OPENED).cookies[LANGUAGE_COOKIE].value == "uk"
    response = client.get("/", headers=OPENED)
    assert response.status_code == 302
    assert response["Location"] == "/uk/"
    # A shared answer always opens in the language it was sent in.
    assert client.get("/", {"amount": "10"}, headers=OPENED).status_code == 200
    assert client.get("/explore/", headers=OPENED).status_code == 200


def test_the_link_to_english_is_a_choice_too(client):
    client.get("/uk/", headers=OPENED)
    response = client.get("/", headers=FOLLOWED)
    assert response.status_code == 200
    assert response.cookies[LANGUAGE_COOKIE].value == "en"
    assert client.get("/", headers=OPENED).status_code == 200


def test_reading_english_only_leaves_no_cookie(client):
    assert LANGUAGE_COOKIE not in client.get("/", headers=OPENED).cookies
    assert LANGUAGE_COOKIE not in client.get("/", headers=FOLLOWED).cookies


def test_the_log_hides_secret_addresses_in_every_language():
    for language in ("", "/uk"):
        confirm = f"{language}/accounts/recovery-email/confirm/"
        assert safe_access_path(f"{confirm}secret/") == f"{confirm}[redacted]/"
        reset = f"{language}/accounts/password/reset/"
        assert safe_access_path(f"{reset}abc/secret/") == f"{reset}[redacted]/"
        assert safe_access_path(f"{reset}sent/") == f"{reset}sent/"


def test_private_pages_stay_out_of_search_in_every_language(client):
    assert "Disallow: /uk/accounts/" in client.get("/robots.txt").content.decode()


def test_the_sitemap_lists_both_languages(client):
    text = client.get("/sitemap.xml").content.decode()
    assert "<loc>http://testserver/explore/</loc>" in text
    assert "<loc>http://testserver/uk/explore/</loc>" in text
    assert 'hreflang="uk" href="http://testserver/uk/explore/"' in text


def test_a_drawing_keeps_numbers_that_a_browser_can_read(client):
    """Ukrainian text writes 12,5. In a drawing that comma would make the line disappear."""

    page = client.get("/uk/time-machine/", {"country": "FI", "year": "1980", "amount": "100"})
    drawings = "".join(re.findall(r"<svg.*?</svg>", page.content.decode(), flags=re.S))

    assert "<polyline" in drawings
    assert not re.search(r'="-?\d+,\d+"', drawings)


def test_reviewed_prose_is_translated_and_the_rest_says_it_is_english():
    with override("uk"):
        assert marked_text("Ukraine is at war.") == "В Україні триває війна."  # noqa: RUF001
        assert marked_text("Nobody translated this.").startswith('<span lang="en">')
    assert marked_text("Ukraine is at war.") == "Ukraine is at war."


@pytest.mark.django_db
def test_the_language_is_remembered_when_the_service_worker_repeats_the_request(client):
    worker = {
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
    }
    client.get("/uk/explore/", headers=worker | {"Referer": "http://testserver/explore/"})
    assert client.cookies["language"].value == "uk"

    typed = client.get("/", headers=worker)
    assert typed.status_code == 302
    assert typed.url == "/uk/"

    # The link to English stays a choice.
    chosen = client.get("/", headers=worker | {"Referer": "http://testserver/uk/"})
    assert chosen.status_code == 200
    assert client.cookies["language"].value == "en"
