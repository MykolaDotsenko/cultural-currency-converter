"""What a visitor must know before money: countries that governments advise against visiting.

A country listed here keeps its rate, prices and guide, because people live there, send money there
and travel there for good reasons. Every page about it says the warning first, and no page suggests
it as a place to go. Read the source again before each release and update ``read_on``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from apps.common.data_text import local_text


@dataclass(frozen=True, slots=True)
class TravelNotice:
    country_code: str
    title: str
    detail: str
    source_name: str
    source_url: str
    source_updated_on: date
    read_on: date
    # Said in place of a list of days off. Empty where the usual calendar applies.
    holidays: str = ""


TRAVEL_NOTICES: dict[str, TravelNotice] = {
    "UA": TravelNotice(
        country_code="UA",
        title="Ukraine is at war.",
        detail=(
            "The UK government advises against all travel to most of the country. Read the advice "
            "of your own government before you plan anything."
        ),
        source_name="UK travel advice for Ukraine",
        source_url="https://www.gov.uk/foreign-travel-advice/ukraine",
        source_updated_on=date(2026, 12, 3),
        read_on=date(2026, 12, 23),
        holidays=(
            "While martial law lasts, public holidays in Ukraine are ordinary working days. "
            "Some shops and offices may still choose to close."
        ),
    ),
}


def travel_notice_for(country_code: str) -> TravelNotice | None:
    return TRAVEL_NOTICES.get(country_code.strip().upper())


def may_be_suggested(country_code: str) -> bool:
    """Whether a page may offer this country to somebody who did not ask for it."""

    return travel_notice_for(country_code) is None


def holidays_note(country_code: str) -> str:
    notice = travel_notice_for(country_code)
    return local_text(notice.holidays) if notice else ""
