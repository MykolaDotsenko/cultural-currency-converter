"""Text that comes from reviewed data, not from a page: prices, payment advice, stories, captions.

The data is written in English. Its translations live in the catalogue ``locale/content``, which
``manage.py content_messages`` keeps complete. The database never holds a translation, so rules
that read the data always read the same words.
"""

from decimal import Decimal

from django.utils.html import format_html
from django.utils.translation import gettext

from apps.common.language import page_language


def local_text(text: str) -> str:
    """The reviewed translation, or the English text when there is none."""

    text = str(text)
    if not text.strip() or page_language() == "en":
        return text
    return gettext(text)


def money_words(template: str, amount: Decimal, shown: str) -> str:
    """A sum with the name of its money: "{} marks" and the number as the page writes it.

    A translation may hold four forms split by "|": for 1, for 2 to 4, for the rest, for fractions.
    """

    forms = local_text(template).split("|")
    if len(forms) == 1:
        return forms[0].format(shown)
    if amount != amount.to_integral_value():
        return forms[3].format(shown)
    last, last_two = abs(int(amount)) % 10, abs(int(amount)) % 100
    if last == 1 and last_two != 11:
        return forms[0].format(shown)
    return forms[1 if 2 <= last <= 4 and not 12 <= last_two <= 14 else 2].format(shown)


def marked_text(text: str) -> str:
    """The same for a page. English that stays English says so, to eyes and to screen readers."""

    text = local_text(text)
    if not text.strip() or page_language() == "en":
        return text
    if any("\u0400" <= letter <= "\u04ff" for letter in text):
        return text
    return format_html('<span lang="en">{}</span> <small>({})</small>', text, gettext("in English"))


def text_language(text: str) -> str:
    """The language a sentence is really in, for its ``lang`` attribute."""

    cyrillic = any("\u0400" <= letter <= "\u04ff" for letter in str(text))
    return page_language() if cyrillic else "en"
