"""Texts that TypeScript writes, sent inside the page.

They arrive with the page, so the first behaviour starts without another request and an offline
copy keeps its language. English needs none: it is written in the code.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from django import template
from django.conf import settings
from django.utils.html import json_script
from django.utils.safestring import SafeString

from apps.common.language import page_language

register = template.Library()


@cache
def _script(language: str) -> SafeString:
    path = Path(settings.BASE_DIR) / "locale" / language / "browser_messages.json"
    if not path.is_file():
        return SafeString("")
    return json_script(json.loads(path.read_text(encoding="utf-8")), "browser-messages")


@register.simple_tag
def browser_messages() -> SafeString:
    return _script(page_language())
