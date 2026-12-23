from django import template
from django.utils.html import format_html
from django.utils.safestring import SafeString

from apps.common.public_pages import canonical_path

register = template.Library()


@register.simple_tag(takes_context=True)
def canonical_link(context: template.Context) -> SafeString | str:
    """Tell search engines the one address of a public page; say nothing about the others."""

    request = context.get("request")
    path = canonical_path(request) if request is not None else ""
    if not path:
        return ""
    return format_html('<link rel="canonical" href="{}">', request.build_absolute_uri(path))
