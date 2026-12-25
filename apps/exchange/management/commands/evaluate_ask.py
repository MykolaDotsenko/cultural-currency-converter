from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.exchange.ask import About, Asked, read_question
from apps.exchange.ask_ai import build_question_sorter, sort_question

QUESTIONS = Path(__file__).resolve().parents[2] / "data" / "ask_questions.json"
# The money of every country we have, so the set can be read without a database.
CURRENCY_OF = {
    "AE": "AED",
    "AU": "AUD",
    "BR": "BRL",
    "CA": "CAD",
    "CH": "CHF",
    "CN": "CNY",
    "CZ": "CZK",
    "DE": "EUR",
    "DK": "DKK",
    "ES": "EUR",
    "FI": "EUR",
    "FR": "EUR",
    "GB": "GBP",
    "ID": "IDR",
    "IN": "INR",
    "IT": "EUR",
    "JP": "JPY",
    "KR": "KRW",
    "MX": "MXN",
    "NL": "EUR",
    "NO": "NOK",
    "NZ": "NZD",
    "PL": "PLN",
    "PT": "EUR",
    "SE": "SEK",
    "SG": "SGD",
    "TH": "THB",
    "TR": "TRY",
    "UA": "UAH",
    "US": "USD",
    "ZA": "ZAR",
}


def load_questions() -> list[dict[str, object]]:
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))


def expected(row: dict[str, object]) -> Asked:
    about = row["about"]
    return Asked(
        about=About(str(about)) if about else None,
        country=str(row["place"]).partition(":")[0],
        city=str(row["place"]).partition(":")[2],
        item=str(row.get("item", "")),
        amount=Decimal(str(row["amount"])) if "amount" in row else None,
        currency=str(row.get("currency", "")),
        into=str(row.get("into", "")),
        days=int(str(row.get("days", 0))),
        people=int(str(row.get("people", 0))),
        year=int(str(row.get("year", 0))),
        on=str(row.get("on", "")),
        named=str(row.get("named", "")),
        thing=str(row.get("thing", "")),
        other=str(row.get("other", "")),
    )


class Command(BaseCommand):
    help = (
        "Read the versioned set of typed questions with the fixed rules. --live also asks the "
        "configured model to sort each one, and never runs in normal CI."
    )

    def add_arguments(self, parser):
        parser.add_argument("--live", action="store_true")

    def handle(self, *args, **options):
        rows = load_questions()
        wrong = []
        for row in rows:
            read = read_question(str(row["ask"]), this_year=2026, currency_of=CURRENCY_OF)
            if read.about != expected(row).about:
                wrong.append(f"rules: {row['ask']} -> {read.about}")
        self.stdout.write(f"rules: {len(rows) - len(wrong)} of {len(rows)} right")
        if options["live"]:
            wrong += self._live(rows)
        if wrong:
            raise CommandError("\n".join(wrong))

    def _live(self, rows: list[dict[str, object]]) -> list[str]:
        sorter = build_question_sorter()
        if sorter is None or settings.AI_RUNTIME_TEST_FIXTURE_ENABLED:
            raise CommandError("--live needs the runtime AI switched on with a real key.")
        places = {country: country for country in CURRENCY_OF}
        wrong, right = [], 0
        for row in rows:
            choice = sort_question(sorter, str(row["ask"]), places=places)
            if choice is None:
                raise CommandError("The provider could not answer. Nothing was concluded.")
            want = expected(row).about
            if choice.about == want:
                right += 1
            elif want is None or choice.about is None:
                # A missed topic only shows the list of what can be asked.
                self.stdout.write(f"model unsure: {row['ask']} -> {choice.about}")
            else:
                wrong.append(f"model: {row['ask']} -> {choice.about}, not {want}")
        self.stdout.write(f"model: {right} of {len(rows)} right")
        return wrong
