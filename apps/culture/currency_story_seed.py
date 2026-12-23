"""Load the reviewed currency stories kept in `data/currency_stories.json`.

Each entry holds the words we publish and, beside them, the sentence of the source that supports
them. The sentence is evidence for reviewers and tests; it is never shown on a page.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from django.db import transaction

from apps.countries.models import Currency
from apps.culture.currency_stories import PART_CATEGORIES, StoryPart
from apps.culture.models import StoryDatePrecision, StoryMoment, StoryMomentStatus
from apps.culture.services import (
    approve_story_moment,
    publish_story_moment,
    retire_story_moment,
)

_STORIES_FILE = Path(__file__).resolve().parent / "data" / "currency_stories.json"


@lru_cache(maxsize=1)
def load_currency_stories() -> tuple[dict[str, Any], ...]:
    return tuple(json.loads(_STORIES_FILE.read_text(encoding="utf-8")))


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


@transaction.atomic
def seed_currency_stories() -> tuple[int, int]:
    """Publish every story once. A higher version replaces the one before it."""

    currencies = {row.code: row for row in Currency.objects.all()}
    created = existing = 0
    for spec in load_currency_stories():
        currency = currencies.get(spec["code"])
        if currency is None:
            continue
        family = f"currency:{spec['code']}:{spec['part']}:"
        external_id = f"{family}{spec.get('version', 1)}"
        if StoryMoment.objects.filter(external_id=external_id).exists():
            existing += 1
            continue
        for earlier in StoryMoment.objects.published().filter(external_id__startswith=family):
            retire_story_moment(earlier)
        moment = StoryMoment.objects.create(
            category=PART_CATEGORIES[StoryPart(spec["part"])],
            title=spec["title"],
            summary=spec["text"],
            start_date=_date(spec["start"]),
            end_date=_date(spec["end"]),
            date_precision=spec["precision"] or StoryDatePrecision.UNKNOWN,
            source_kind=spec["source_kind"],
            source_name=spec["source_name"],
            source_url=spec["source_url"],
            second_source_name=spec["source2_name"],
            second_source_url=spec["source2_url"],
            external_id=external_id,
            verified_at=datetime.combine(
                date.fromisoformat(spec["checked"]), datetime.min.time(), tzinfo=UTC
            ),
            relevance_weight=80,
            status=StoryMomentStatus.NEEDS_REVIEW,
        )
        moment.currencies.set([currency])
        publish_story_moment(approve_story_moment(moment))
        created += 1
    return created, existing
