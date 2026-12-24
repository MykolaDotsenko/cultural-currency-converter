from django import template
from django.conf import settings
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString

from apps.common.language import address_in
from apps.common.public_pages import canonical_path

register = template.Library()


@register.simple_tag(takes_context=True)
def canonical_link(context: template.Context) -> SafeString | str:
    """Tell search engines the address of a public page in each language, and nothing else."""

    request = context.get("request")
    path = canonical_path(request) if request is not None else ""
    if not path:
        return ""
    here = format_html('<link rel="canonical" href="{}">', request.build_absolute_uri(path))
    others = format_html_join(
        "",
        '<link rel="alternate" hreflang="{}" href="{}">',
        (
            (code, request.build_absolute_uri(address_in(path, language)))
            for code, language in (
                *((code, code) for code, _name in settings.LANGUAGES),
                ("x-default", settings.LANGUAGE_CODE),
            )
        ),
    )
    return here + others
