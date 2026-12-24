"""Official figures and public holidays as the same short list the prices use."""

from __future__ import annotations

from collections.abc import Iterable

from django.utils.translation import gettext as _


def fact_sources(rows: Iterable[dict[str, object]]) -> tuple[dict[str, object], ...]:
    """Name each source once; say what it covers only when there are several."""

    rows = tuple(rows)
    by_source: dict[tuple[object, ...], list[str]] = {}
    for row in rows:
        key = (row["source_name"], row["source_url"], row.get("source_detail", ""))
        by_source.setdefault(key, []).append(str(row["label"]))
    return tuple(
        {
            "covers": ", ".join(labels) if len(by_source) > 1 else "",
            "name": name,
            "url": url,
            "detail": detail,
        }
        for (name, url, detail), labels in by_source.items()
    )


def build_economic_facts(economic: dict[str, object] | None) -> dict[str, object] | None:
    metrics = [
        metric
        for metric in (
            (economic or {}).get("inflation"),
            (economic or {}).get("price_level"),
        )
        if isinstance(metric, dict)
    ]
    if not metrics:
        return None
    rows = tuple(
        {
            "label": metric["label"],
            "note": f"{metric['interpretation']}, {metric['period']}"
            if metric["interpretation"]
            else metric["period"],
            "value": metric["value_text"],
            "source_name": metric["source_name"],
            "source_url": metric["source_url"],
            # A final figure needs no remark, an estimate or a preliminary one does.
            "source_detail": "" if metric["is_final"] else str(metric["status"]).lower(),
        }
        for metric in metrics
    )
    return {"rows": rows, "sources": fact_sources(rows)}


def build_holiday_facts(calendar: dict[str, object] | None) -> dict[str, object] | None:
    if calendar is None:
        return None
    holidays = (*calendar["today"], *calendar["upcoming"])
    if not holidays:
        return None
    rows = tuple(
        {
            "label": holiday["name"],
            "note": ". ".join(
                part
                for part in (_("Today") if holiday["is_today"] else "", holiday["note"])
                if part
            ),
            "value": holiday["date"],
            "source_name": holiday["source_name"],
            "source_url": holiday["source_url"],
        }
        for holiday in holidays
    )
    return {"rows": rows, "sources": fact_sources(rows)}
