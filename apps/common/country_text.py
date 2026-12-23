"""Country names as they read inside an English sentence."""

_NEEDS_ARTICLE = frozenset({"Bahamas", "Czech Republic", "Maldives", "Netherlands", "Philippines"})


def country_in_sentence(name: str) -> str:
    """Return "the United States" but "Japan"."""

    return f"the {name}" if name.startswith("United ") or name in _NEEDS_ARTICLE else name
