"""Counted words. Ukrainian has three forms after a number, so no page glues an ending itself."""

from collections.abc import Sequence

from django.utils.translation import gettext, ngettext, pgettext


def join_words(parts: Sequence[object]) -> str:
    """ "a", "a and b", "a, b and c"."""

    words = [str(part) for part in parts]
    if len(words) < 2:
        return "".join(words)
    return gettext("%(first)s and %(last)s") % {"first": ", ".join(words[:-1]), "last": words[-1]}


def days_text(count: int) -> str:
    return ngettext("%(count)s day", "%(count)s days", count) % {"count": count}


def such_days_text(count: int) -> str:
    return ngettext("%(count)s such day", "%(count)s such days", count) % {"count": count}


def starts_text(days: int) -> str:
    if days == 0:
        return gettext("Starts today")
    if days == 1:
        return gettext("Starts tomorrow")
    return ngettext("Starts in %(count)s day", "Starts in %(count)s days", days) % {"count": days}


def travelers_text(count: int) -> str:
    return ngettext("%(count)s traveler", "%(count)s travelers", count) % {"count": count}


def people_text(count: int) -> str:
    return ngettext("%(count)s person", "%(count)s people", count) % {"count": count}


def countries_text(count: int) -> str:
    return ngettext("%(count)s country", "%(count)s countries", count) % {"count": count}


def cities_text(count: int) -> str:
    return ngettext("%(count)s city", "%(count)s cities", count) % {"count": count}


def places_text(count: int) -> str:
    return ngettext("%(count)s place", "%(count)s places", count) % {"count": count}


def prices_text(count: int) -> str:
    return ngettext("%(count)s price", "%(count)s prices", count) % {"count": count}


def local_prices_text(count: int) -> str:
    return ngettext("%(count)s local price", "%(count)s local prices", count) % {"count": count}


def figures_text(count: int) -> str:
    return ngettext("%(count)s figure", "%(count)s figures", count) % {"count": count}


def sources_text(count: int) -> str:
    return ngettext("%(count)s source", "%(count)s sources", count) % {"count": count}


def examples_text(count: int) -> str:
    return ngettext("%(count)s checked example", "%(count)s checked examples", count) % {
        "count": count
    }


def _whole(text: str) -> int | None:
    digits = text.replace("\u00a0", "")
    return int(digits) if digits.isdigit() else None


def times_text(text: str) -> str:
    """A multiple such as "6.3 times". A fraction takes its own form in Ukrainian."""

    whole = _whole(text)
    if whole is None:
        return pgettext("a number with a fraction", "%(count)s times") % {"count": text}
    return ngettext("%(count)s time", "%(count)s times", whole) % {"count": text}


def about_days_text(text: str) -> str:
    whole = _whole(text)
    if whole is None:
        return pgettext("a number with a fraction", "about %(count)s days") % {"count": text}
    return ngettext("about %(count)s day", "about %(count)s days", whole) % {"count": text}


def about_months_text(text: str) -> str:
    whole = _whole(text)
    if whole is None:
        return pgettext("a number with a fraction", "about %(count)s months") % {"count": text}
    return ngettext("about %(count)s month", "about %(count)s months", whole) % {"count": text}


def about_years_text(text: str) -> str:
    whole = _whole(text)
    if whole is None:
        return pgettext("a number with a fraction", "about %(count)s years") % {"count": text}
    return ngettext("about %(count)s year", "about %(count)s years", whole) % {"count": text}
