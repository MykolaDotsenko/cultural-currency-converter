"""Everything a start of the server needs, in one process (ADR-053).

The free server sleeps and starts again many times a day on a small part of a processor. Each
command of its own costs seconds there, and so does loading facts that are already loaded.
"""

from __future__ import annotations

import signal
from collections.abc import Iterator
from contextlib import contextmanager

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.common.models import ReleaseData
from apps.common.release_identity import get_deployed_revision

_LOADERS = ("seed_reference_data", "seed_story_data", "seed_destination_context")
_ADVISORY_LOCK_KEY = 3_114_825_700_130
_RATES_SECONDS = 20


class Command(BaseCommand):
    help = "Bring the database to this release and read the rates before the server starts."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--load-release-data",
            action="store_true",
            help="Load the facts of this release, unless this database already holds them.",
        )

    def handle(self, *args, **options) -> None:
        call_command("migrate", interactive=False, stdout=self.stdout)
        # A database without a catalog is an installation, not a start: this stops here.
        call_command("check_reference_catalog", stdout=self.stdout)
        if options["load_release_data"]:
            self._load_release_data()
        self._read_rates()

    def _load_release_data(self) -> None:
        revision = get_deployed_revision()
        loaded = ReleaseData.objects.filter(revision=revision)
        if revision and loaded.exists():
            self.stdout.write("Facts of this release are already loaded.")
            return
        # All or nothing: a start that is cut off leaves no mark and the next one loads again.
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_ADVISORY_LOCK_KEY])
                if revision and loaded.exists():
                    # Another start loaded them while this one waited for the lock.
                    return
            for loader in _LOADERS:
                call_command(loader, stdout=self.stdout)
            call_command("check_reference_catalog", stdout=self.stdout)
            if revision:
                ReleaseData.objects.update_or_create(
                    pk=ReleaseData.ONLY_ROW, defaults={"revision": revision}
                )

    def _read_rates(self) -> None:
        """The first visitor should find an answer. Rates are no reason not to start."""

        try:
            with _at_most(_RATES_SECONDS):
                call_command("warm_last_rates", stdout=self.stdout)
        except Exception as exc:
            self.stderr.write(f"No rates were read before the start: {type(exc).__name__}.")


@contextmanager
def _at_most(seconds: int) -> Iterator[None]:
    def stop(*_):
        raise TimeoutError

    before = signal.signal(signal.SIGALRM, stop)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)
