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


def place_label(city: str, country: str) -> str:
    """The English "Tokyo, Japan"; "Singapore" once, because the city is the country."""

    return f"{city}, {country}" if city and city != country else country


def local_name(name: str) -> str:
    """A country, city or currency on its own, in the reader's language.

    "Kraków, Poland" is translated part by part.
    """

    if not name or page_language() == "en":
        return name
    return ", ".join(gettext(part) for part in _bare(name).split(", "))


# Ukrainian letters that Unicode does not keep in the order of the alphabet.
_ALPHABET = {
    letter: chr(0xE000 + place)
    for place, letter in enumerate(
        "\u0430\u0431\u0432\u0433\u0491\u0434\u0435\u0454\u0436\u0437\u0438\u0456\u0457\u0439\u043a\u043b\u043c\u043d\u043e\u043f\u0440\u0441\u0442\u0443\u0444\u0445\u0446\u0447\u0448\u0449\u044c\u044e\u044f"
    )
}


def spelled_order(text: str) -> str:
    """A key that sorts words the way a dictionary of the page's language does."""

    return "".join(_ALPHABET.get(letter, letter) for letter in text.casefold())


def local_order(name: str) -> str:
    return spelled_order(local_name(name))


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
