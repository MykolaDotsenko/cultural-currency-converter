"""Codes with which the owner proves the site to a search engine. They are public, not secrets."""

from __future__ import annotations

import re
from collections.abc import Mapping

from config.environment import ConfigurationError

_CODE = re.compile(r"[A-Za-z0-9_-]{8,128}")
# The variable an owner fills in, and the tag its search engine looks for on the home page.
_TAGS = {
    "GOOGLE_SITE_VERIFICATION": "google-site-verification",
    "BING_SITE_VERIFICATION": "msvalidate.01",
}


def load_site_verification(environ: Mapping[str, str]) -> dict[str, str]:
    found = {}
    for variable, tag in _TAGS.items():
        code = environ.get(variable, "").strip()
        if not code:
            continue
        if not _CODE.fullmatch(code):
            raise ConfigurationError(
                f"{variable} must hold only the code from the content attribute, not the whole tag."
            )
        found[tag] = code
    return found
