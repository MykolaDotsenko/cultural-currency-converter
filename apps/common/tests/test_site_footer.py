"""The foot of every page: where it leads, what it marks and what it leaves out."""

import re

import pytest
from django.urls import reverse

from apps.common.templatetags.site_footer import _GROUPS

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_assets")]


@pytest.fixture
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def _footer(client, path):
    html = client.get(path).content.decode()
    assert html.count("<footer") == 1
    return html[html.index("<footer") : html.index("</footer>")]


@pytest.mark.parametrize("prefix", ["/", "/uk/"])
def test_every_link_of_the_footer_opens_a_page(client, prefix):
    links = re.findall(r'<li>\s*<a href="(/[^"]*)"', _footer(client, f"{prefix}privacy/"))

    assert len(links) == sum(len(entries) for _title, entries in _GROUPS)
    for link in links:
        assert link.startswith(prefix)
        assert client.get(link).status_code == 200, link


def test_the_footer_marks_the_open_page_and_no_other(client):
    footer = _footer(client, reverse("privacy"))

    assert footer.count("aria-current") == 1
    assert re.search(r'href="/privacy/"\s+aria-current="page"', footer)


def test_the_currency_converter_is_marked_only_in_its_own_mode(client):
    assert "aria-current" not in _footer(client, "/")
    assert re.search(
        r'href="/\?choose=currency"\s+aria-current="page"', _footer(client, "/?choose=currency")
    )


def test_every_group_of_links_has_a_name(client):
    footer = _footer(client, "/privacy/")

    names = re.findall(r'<ul aria-labelledby="([^"]+)"', footer)
    assert len(names) == len(_GROUPS)
    assert all(f'id="{name}"' in footer for name in names)


def test_an_address_to_write_to_is_shown_only_when_there_is_one(client, settings):
    settings.PRIVACY_CONTACT = ""
    assert "mailto:" not in _footer(client, "/privacy/")

    settings.PRIVACY_CONTACT = "data@example.com"
    assert 'href="mailto:data@example.com"' in _footer(client, "/privacy/")


def test_a_missing_page_keeps_the_footer(client):
    assert client.get("/no-such-page/").status_code == 404
    assert "<footer" in client.get("/no-such-page/").content.decode()


def test_the_way_back_to_the_top_has_a_target(client):
    html = client.get("/privacy/").content.decode()

    # Without a real target the keyboard would stay at the foot of the page.
    assert 'href="#top"' in html
    assert html.count('id="top"') == 1
