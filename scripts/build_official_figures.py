"""Save the official figures that a fresh installation starts with.

It asks the World Bank and Eurostat through the same clients as ``sync_economic_context`` and
writes the answers to a file, so that a new site is not empty before its first scheduled import::

    python scripts/build_official_figures.py

Both sources allow reuse with attribution: the World Bank under CC BY 4.0, Eurostat under the
reuse policy of the European Commission. Every row keeps the name and the page of its source.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from integrations.economic_data import (  # noqa: E402
    EurostatEconomicClient,
    WorldBankEconomicClient,
)

OUTPUT = ROOT / "apps/culture/data/official_figures.json"

COUNTRIES = {
    "AE": "ARE", "AU": "AUS", "BR": "BRA", "CA": "CAN", "CH": "CHE", "CN": "CHN",
    "CZ": "CZE", "DE": "DEU", "DK": "DNK", "ES": "ESP", "FI": "FIN", "FR": "FRA",
    "GB": "GBR", "ID": "IDN", "IN": "IND", "IT": "ITA", "JP": "JPN", "KR": "KOR",
    "MX": "MEX", "NL": "NLD", "NO": "NOR", "NZ": "NZL", "PL": "POL", "PT": "PRT",
    "SE": "SWE", "SG": "SGP", "TH": "THA", "TR": "TUR", "UA": "UKR", "US": "USA", "ZA": "ZAF",
}  # fmt: skip


def main() -> int:
    eurostat = EurostatEconomicClient(timeout_seconds=30)
    with ThreadPoolExecutor(max_workers=3) as pool:
        monthly = [row for rows in pool.map(eurostat.fetch_country, COUNTRIES) for row in rows]
    annual = WorldBankEconomicClient(timeout_seconds=30).fetch_countries(
        {iso3: iso2 for iso2, iso3 in COUNTRIES.items()}
    )
    to_iso2 = {iso3: iso2 for iso2, iso3 in COUNTRIES.items()}
    rows = sorted(
        (
            {
                "country": to_iso2.get(row.country_code, row.country_code),
                "indicator": row.indicator,
                "source": row.source,
                "source_name": row.source_name,
                "source_dataset": row.source_dataset,
                "source_url": row.source_url,
                "value": str(round(row.value, 2)),
                "unit": row.unit,
                "benchmark": row.benchmark_label,
                "period": row.period_start.isoformat(),
                "frequency": row.frequency,
                "status": row.observation_status,
                "retrieved": row.retrieved_at.date().isoformat(),
            }
            for row in (*annual, *monthly)
        ),
        key=lambda row: (row["country"], row["indicator"], row["source"]),
    )
    for indicator in ("inflation_yoy", "price_level_index"):
        missing = COUNTRIES.keys() - {r["country"] for r in rows if r["indicator"] == indicator}
        if missing:
            raise SystemExit(f"No {indicator} for {', '.join(sorted(missing))}.")
    lines = ",\n".join(f"  {json.dumps(row, ensure_ascii=False)}" for row in rows)
    OUTPUT.write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    print(f"Wrote {len(rows)} figures to {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
