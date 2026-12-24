"""How a page was opened, as the browser tells it. Nothing here is kept.

Our service worker repeats every page request, and the repeated one looks different: its
destination is "empty", and an address typed by hand says "same-origin" like a link of ours.
Only a link leaves a `Referer`, so that header settles the difference.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from django.http import HttpRequest

_THROUGH_WORKER = "empty"


def opens_page(request: HttpRequest) -> bool:
    """A person opened a page. Pictures, fragments and forms follow the page around them."""

    aim = request.headers.get("Sec-Fetch-Dest")
    return request.method == "GET" and (
        aim == "document"
        or (aim == _THROUGH_WORKER and request.headers.get("Sec-Fetch-Mode") == "navigate")
    )


def own_page_before(request: HttpRequest) -> tuple[str, str]:
    """The path and query of the page of ours the person was on, or two empty strings."""

    address = request.headers.get("HX-Current-URL") or request.headers.get("Referer") or ""
    try:
        parts = urlsplit(address)
    except ValueError:
        return "", ""
    return (parts.path, parts.query) if parts.netloc == request.get_host() else ("", "")


def from_inside(request: HttpRequest) -> bool:
    """The page was opened from another page of this site."""

    if request.headers.get("Sec-Fetch-Site") != "same-origin":
        return False
    return (
        request.headers.get("Sec-Fetch-Dest") != _THROUGH_WORKER
        or own_page_before(request)[0] != ""
    )
