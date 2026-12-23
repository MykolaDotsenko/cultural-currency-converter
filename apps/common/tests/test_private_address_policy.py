from __future__ import annotations

from pathlib import Path

from django.conf import settings

from apps.common.security import PRIVATE_ADDRESS_POLICY

# A file of its own without a single form, so hiding the address from our server costs nothing.
_WITHOUT_FORMS = {"apps/travel/offline_pack_web.py"}


def test_private_pages_keep_their_forms_working() -> None:
    """Under "no-referrer" a browser sends "Origin: null", and Django refuses every form."""

    base = Path(settings.BASE_DIR)
    strict = {
        str(path.relative_to(base))
        for path in (base / "apps").rglob("*.py")
        if "tests" not in path.parts and '"Referrer-Policy"] = "no-referrer"' in path.read_text()
    }

    assert PRIVATE_ADDRESS_POLICY == "same-origin"
    assert strict == _WITHOUT_FORMS
    assert "<form" not in (base / "templates/travel/offline_destination_pack.html").read_text()
