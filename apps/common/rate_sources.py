"""The banks behind a reference rate, short enough for one line."""

from collections.abc import Sequence

from django.utils.translation import ngettext

_NAMED = 3
_BEST_KNOWN = "ECB"


def rate_sources_text(provider_keys: Sequence[str]) -> str:
    """Name up to three sources. A rate made from dozens names one and counts the others.

    The details of a conversion list every source.
    """

    names = [key.upper() for key in provider_keys]
    if len(names) <= _NAMED:
        return ", ".join(names)
    first = _BEST_KNOWN if _BEST_KNOWN in names else names[0]
    others = len(names) - 1
    return ngettext(
        "%(first)s and %(count)s more source",
        "%(first)s and %(count)s more sources",
        others,
    ) % {"first": first, "count": others}
