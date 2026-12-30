from __future__ import annotations

import json
import re
from collections.abc import Mapping
from html import unescape

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import gettext as _

from apps.common.language import address_in, page_language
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


# The size of the picture in ``static/images/brand``, drawn by scripts/build_brand_images.py.
_LINK_PICTURE_SIZE = ("1200", "630")
_LOCALES = {"en": "en_US", "uk": "uk_UA"}
_META = re.compile(r'<meta\s+(?:name|property)="([^"]+)"\s+content="([^"]*)"')
_TITLE = re.compile(r"<title>(.*?)</title>", re.DOTALL)


# A list of results cuts a longer title, and shows the name of the site above it anyway.
_LONGEST_TITLE = 60


def _short_title(found: re.Match[str]) -> str:
    """Leave out the name of the site where it would push the words of the page out of sight."""

    words = " ".join(found[1].split())
    if len(unescape(words)) > _LONGEST_TITLE:
        words = words.removesuffix(f"· {_('Cultural Currency Converter')}").rstrip()
    return f"<title>{words}</title>"


class LinkPreviewNode(template.Node):
    def __init__(self, nodelist: template.NodeList) -> None:
        self.nodelist = nodelist

    def render(self, context: template.Context) -> str:
        head = _TITLE.sub(_short_title, self.nodelist.render(context), count=1)
        given = {name: unescape(content) for name, content in _META.findall(head)}
        wanted = [
            (name, content)
            for name, content in self._defaults(context, head, given).items()
            if content and name not in given
        ]
        return head + format_html_join(
            "\n",
            '<meta {}="{}" content="{}">',
            (
                ("name" if name.startswith("twitter:") else "property", name, content)
                for name, content in wanted
            ),
        )

    @staticmethod
    def _defaults(context: template.Context, head: str, given: Mapping[str, str]) -> dict[str, str]:
        name = _("Cultural Currency Converter")
        title = _TITLE.search(head)
        words = " ".join(unescape(title[1]).split()) if title else name
        language = page_language()
        tags = {
            "og:site_name": name,
            "og:type": "website",
            "og:locale": _LOCALES.get(language, ""),
            # The name stands beside the title already.
            "og:title": words.removesuffix(f"· {name}").rstrip(),
            "og:description": given.get("description", ""),
            "twitter:card": "summary_large_image",
        }
        request = context.get("request")
        if request is None:
            return tags
        if path := canonical_path(request):
            tags["og:url"] = request.build_absolute_uri(address_in(path, language))
        if "og:image" not in given:
            picture = static(f"images/brand/link-{'uk' if language == 'uk' else 'en'}.jpg")
            tags["og:image"] = request.build_absolute_uri(picture)
            tags["og:image:width"], tags["og:image:height"] = _LINK_PICTURE_SIZE
            tags["og:image:alt"] = _("Your money, there and then.")
        return tags


@register.tag
def link_preview(parser: template.base.Parser, token: template.base.Token) -> LinkPreviewNode:
    """Complete the head of a page, so a link to any page shows words and a picture of its own.

    A page states only what differs; the rest comes from its title, its description and the brand.
    """

    nodelist = parser.parse(("endlink_preview",))
    parser.delete_first_token()
    return LinkPreviewNode(nodelist)


def _structured(data: Mapping[str, object]) -> SafeString:
    """JSON for search engines. The browser never runs it, so the content policy allows it."""

    text = json.dumps(
        {"@context": "https://schema.org", **data}, ensure_ascii=False, separators=(",", ":")
    )
    for sign, code in (("<", "\\u003C"), (">", "\\u003E"), ("&", "\\u0026")):
        text = text.replace(sign, code)
    return format_html('<script type="application/ld+json">{}</script>', mark_safe(text))


@register.simple_tag(takes_context=True)
def site_details(context: template.Context) -> SafeString | str:
    """The name of the site, what it does, and the owner's codes for search engines."""

    request = context.get("request")
    if request is None or not canonical_path(request):
        return ""
    language = page_language()
    name = _("Cultural Currency Converter")
    address = request.build_absolute_uri(address_in("/", language))
    codes = format_html_join(
        "", '<meta name="{}" content="{}">', settings.SITE_VERIFICATION.items()
    )
    return codes + _structured(
        {
            "@graph": [
                {
                    "@type": "WebSite",
                    "name": name,
                    "url": address,
                    "inLanguage": language,
                    "description": _("Your money, there and then."),
                },
                {
                    "@type": "WebApplication",
                    "name": name,
                    "url": address,
                    "inLanguage": language,
                    "applicationCategory": "TravelApplication",
                    "operatingSystem": "Any",
                    "browserRequirements": "Works without JavaScript",
                    "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
                },
            ]
        }
    )


@register.simple_tag(takes_context=True)
def picture_details(
    context: template.Context,
    *,
    src: str,
    caption: str,
    creator: str,
    licence_url: str,
    file_page: str,
) -> SafeString | str:
    """Who made a picture and under which licence, so that image search can say so too."""

    request = context.get("request")
    if request is None or not canonical_path(request):
        return ""
    data = {
        "@type": "ImageObject",
        "contentUrl": request.build_absolute_uri(src),
        "caption": caption,
        "creditText": creator,
        "license": licence_url,
        "acquireLicensePage": file_page,
    }
    return _structured({name: value for name, value in data.items() if value})


@register.simple_tag(takes_context=True)
def page_trail(context: template.Context, *steps: str) -> SafeString | str:
    """Where a page stands on the site: names and addresses in turn, from the widest inwards."""

    request = context.get("request")
    if request is None or not canonical_path(request):
        return ""
    pairs = zip(steps[::2], steps[1::2], strict=True)
    return _structured(
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": place,
                    "name": str(name),
                    "item": request.build_absolute_uri(address),
                }
                for place, (name, address) in enumerate(pairs, start=1)
            ],
        }
    )
