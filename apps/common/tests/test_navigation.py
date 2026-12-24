import pytest
from django.test import RequestFactory

from apps.common.navigation import from_inside, opens_page

OURS = "http://testserver/explore/"
PLAIN = {"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
# What Chromium sent through our service worker on 24 December 2026.
WORKER = {"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "empty"}


@pytest.mark.parametrize(
    ("headers", "opened", "inside"),
    [
        (PLAIN | {"Sec-Fetch-Site": "none"}, True, False),
        (PLAIN | {"Sec-Fetch-Site": "same-origin"}, True, True),
        (PLAIN | {"Sec-Fetch-Site": "cross-site"}, True, False),
        (WORKER | {"Sec-Fetch-Site": "same-origin"}, True, False),
        (WORKER | {"Sec-Fetch-Site": "same-origin", "Referer": OURS}, True, True),
        (WORKER | {"Sec-Fetch-Site": "cross-site", "Referer": "https://a.example/"}, True, False),
        ({"Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"}, False, False),
        ({"Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Dest": "image"}, False, False),
        ({}, False, False),
    ],
)
def test_a_page_request_is_read_with_and_without_the_service_worker(headers, opened, inside):
    request = RequestFactory().get("/", headers=headers)
    assert (opens_page(request), from_inside(request)) == (opened, inside)
