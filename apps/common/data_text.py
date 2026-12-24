"""Text that comes from reviewed data, not from a page: prices, payment advice, stories, captions.

The data is written in English. Its translations live in the catalogue ``locale/content``, which
``manage.py content_messages`` keeps complete. The database never holds a translation, so rules
that read the data always read the same words.
"""

from django.utils.html import format_html
from django.utils.translation import gettext

from apps.common.language import page_language


def local_text(text: str) -> str:
    """The reviewed translation, or the English text when there is none."""

    text = str(text)
    if not text.strip() or page_language() == "en":
        return text
    return gettext(text)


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
