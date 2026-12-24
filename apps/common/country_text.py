"""Names of places as they read inside a sentence.

Everything in the code and in the components carries the English name from the database. A name is
turned into the reader's language only where it is shown, in the form that the sentence needs:
English adds an article ("in the United States"), Ukrainian changes the ending.
"""

from django.utils.translation import gettext, pgettext

from apps.common.language import page_language

# The two forms of a name that a catalogue keeps beside the plain one.
IN_PLACE = "in a place"
OF_PLACE = "of a place"

_NEEDS_ARTICLE = frozenset({"Bahamas", "Czech Republic", "Maldives", "Netherlands", "Philippines"})


def with_article(name: str) -> str:
    """The English name inside an English sentence. Safe to apply twice."""

    return f"the {name}" if name.startswith("United ") or name in _NEEDS_ARTICLE else name


def local_name(name: str) -> str:
    """A country, city or currency on its own, in the reader's language.

    "Kraków, Poland" is translated part by part.
    """

    if not name or page_language() == "en":
        return name
    return ", ".join(gettext(part) for part in _bare(name).split(", "))


def _bare(name: str) -> str:
    """The name as the database has it, without an article that a sentence added."""

    return name.removeprefix("the ") if name.startswith("the ") else name


def country_in_sentence(name: str) -> str:
    """Return "the United States" but "Japan"."""

    return with_article(name) if page_language() == "en" else local_name(name)


def in_place(name: str) -> str:
    """Return "in the United States", "in Tokyo"."""

    if page_language() == "en" or not name:
        return f"in {with_article(name)}"
    # The preposition changes with the next sound, so the catalogue holds both words together.
    name = _bare(name)
    found = pgettext(IN_PLACE, name)
    return found if found != name else f"\u0443 {local_name(name)}"


def of_place(name: str) -> str:
    """The form after "of", "from" and "to". The sentence brings its own preposition."""

    if page_language() == "en" or not name:
        return with_article(name)
    name = _bare(name)
    found = pgettext(OF_PLACE, name)
    return found if found != name else local_name(name)
