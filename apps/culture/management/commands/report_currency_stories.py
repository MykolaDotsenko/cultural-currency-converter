from __future__ import annotations

import json

from django.core.management.base import BaseCommand, CommandError

from apps.countries.models import Currency
from apps.culture.currency_stories import story_gaps


class Command(BaseCommand):
    help = "List the currencies that lack a reviewed story about their name, beginning or a fact."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", dest="as_json")
        parser.add_argument("--strict", action="store_true", help="Fail when any part is missing.")

    def handle(self, *args, **options):
        codes = tuple(Currency.objects.with_guide().order_by("code").values_list("code", flat=True))
        gaps = {
            code: [part.value for part in missing] for code, missing in story_gaps(codes).items()
        }
        if options["as_json"]:
            self.stdout.write(json.dumps({"currencies": len(codes), "gaps": gaps}, sort_keys=True))
        else:
            for code, missing in sorted(gaps.items()):
                self.stdout.write(f"{code}: missing {', '.join(missing)}")
            self.stdout.write(f"{len(codes) - len(gaps)} of {len(codes)} currencies are complete.")
        if options["strict"] and gaps:
            raise CommandError(f"{len(gaps)} currencies have gaps in their stories.")
