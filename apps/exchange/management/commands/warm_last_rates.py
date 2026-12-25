from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.exchange.config import load_fx_runtime_config
from apps.exchange.last_rates import LastRateStore
from apps.exchange.web.live_rate import NEWEST_FOR


class Command(BaseCommand):
    help = (
        "Read one table of rates before the first visitor comes, so the converter opens with an "
        "answer. A rate service that is silent is not a failure: the page then asks by itself."
    )

    def handle(self, *args, **options):
        read = LastRateStore().fill_table(
            load_fx_runtime_config().build_provider(), now=timezone.now(), good_for=NEWEST_FOR
        )
        self.stdout.write(f"Rates read: {read}.")
