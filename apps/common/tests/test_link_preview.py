import json
import re
from html import unescape

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse
from PIL import Image

from apps.common.public_pages import OPEN_PAGES
from config.environment import ConfigurationError
from config.search import load_site_verification

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def _tags(body: str) -> dict[str, str]:
    found = re.findall(r'<meta\s+(?:name|property)="([^"]+)"\s+content="([^"]*)"', body)
    names = [name for name, _content in found if name.startswith(("og:", "twitter:"))]
    assert len(names) == len(set(names)), "a tag is stated twice"
    return {name: unescape(content) for name, content in found}


def _structured(body: str) -> list[dict]:
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.DOTALL)
    return [json.loads(text) for text in scripts]


@pytest.mark.parametrize("name", OPEN_PAGES)
@pytest.mark.parametrize("prefix", ["", "/uk"])
def test_a_link_to_any_open_page_shows_words_and_a_picture(client, name, prefix):
    address = prefix + reverse(name)
    response = client.get(address)
    assert response.status_code == 200
    tags = _tags(response.content.decode())

    assert tags["og:site_name"] == "Cultural Currency Converter"
    assert tags["og:url"] == f"http://testserver{address}"
    assert tags["og:locale"] == ("uk_UA" if prefix else "en_US")
    assert tags["og:title"] and "· Cultural" not in tags["og:title"]
    assert tags["og:description"]
    assert tags["og:image"].startswith("http://testserver/")
    assert tags["og:image:alt"]
    assert tags["twitter:card"] == "summary_large_image"


def test_a_shared_answer_does_not_claim_the_address_of_the_empty_page(client):
    address = reverse("time_machine") + "?country=JP&year=1985&amount=1000"
    assert "og:url" not in _tags(client.get(address).content.decode())


@pytest.mark.parametrize("language", ["en", "uk"])
def test_the_picture_of_the_brand_has_the_size_messengers_expect(language):
    file = finders.find(f"images/brand/link-{language}.jpg")
    with Image.open(file) as picture:
        assert picture.size == (1200, 630)


def test_the_home_page_names_the_site_for_search_engines(client, settings):
    settings.SITE_VERIFICATION = {"google-site-verification": "abc_DEF-12345"}
    home = client.get("/uk/").content.decode()

    (details,) = _structured(home)
    site, app = details["@graph"]
    assert site["@type"] == "WebSite"
    assert site["name"] == app["name"] == "Cultural Currency Converter"
    assert site["url"] == "http://testserver/uk/"
    assert app["offers"]["price"] == "0"
    assert _tags(home)["google-site-verification"] == "abc_DEF-12345"
    # An answer kept in the query is not the home page.
    assert not _structured(client.get("/?load=1").content.decode())
    assert "google-site-verification" not in client.get(reverse("ask")).content.decode()


def test_site_codes_are_optional_and_must_be_codes():
    assert load_site_verification({}) == {}
    assert load_site_verification(
        {"GOOGLE_SITE_VERIFICATION": " abcDEF_-123 ", "BING_SITE_VERIFICATION": ""}
    ) == {"google-site-verification": "abcDEF_-123"}
    with pytest.raises(ConfigurationError, match="only the code"):
        load_site_verification({"BING_SITE_VERIFICATION": '<meta name="msvalidate.01">'})


def test_the_name_of_the_site_leaves_a_title_only_when_it_would_be_cut(client):
    def title(address: str) -> str:
        body = client.get(address).content.decode()
        return " ".join(unescape(re.search(r"<title>(.*?)</title>", body, re.DOTALL)[1]).split())

    assert title(reverse("bill")) == "A restaurant bill abroad: tip and split"
    assert title(reverse("daily_riddle")).endswith("· Cultural Currency Converter")
    assert title("/uk" + reverse("bill")).count("Cultural Currency Converter") <= 1
