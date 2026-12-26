from django import template

from apps.common import data_text

register = template.Library()


@register.filter
def marked_text(text: object) -> str:
    """Reviewed prose on a page. Untranslated English is marked as English."""

    return data_text.marked_text(str(text or ""))


@register.filter
def local_text(text: object) -> str:
    """The same words as plain text, for titles and for what a picture shows."""

    return data_text.local_text(str(text or ""))


@register.filter
def text_language(text: object) -> str:
    return data_text.text_language(str(text or ""))
