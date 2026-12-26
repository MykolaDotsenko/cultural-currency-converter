"""One command prepares the database, and loads the facts of a release only once (ADR-053)."""

import signal
import time

import pytest
from django.core.management import CommandError, call_command

from apps.common.management.commands import prepare_start
from apps.common.models import ReleaseData
from apps.countries.models import Country, CountryCurrency

pytestmark = pytest.mark.django_db

FIRST, SECOND = "a" * 40, "b" * 40


@pytest.fixture(autouse=True)
def _release(monkeypatch):
    monkeypatch.delenv("APP_RELEASE_SHA", raising=False)
    monkeypatch.setenv("RENDER_GIT_COMMIT", FIRST)


@pytest.fixture
def steps(monkeypatch):
    """The real command, with a note of what it called."""

    called = []

    def note(name, *args, **options):
        called.append(name)
        if name == "migrate":
            return None
        return call_command(name, *args, **options)

    monkeypatch.setattr(prepare_start, "call_command", note)
    return called


@pytest.fixture
def _catalog(db):
    call_command("seed_reference_data", verbosity=0)


def _loaders(steps):
    return [name for name in steps if name.startswith("seed_")]


@pytest.mark.usefixtures("_catalog")
def test_the_facts_of_a_release_are_loaded_once(steps, monkeypatch):
    call_command("prepare_start", load_release_data=True)
    assert _loaders(steps) == [
        "seed_reference_data",
        "seed_story_data",
        "seed_destination_context",
    ]
    assert steps[0] == "migrate" and steps[-1] == "warm_last_rates"

    steps.clear()
    call_command("prepare_start", load_release_data=True)
    assert _loaders(steps) == []
    assert steps[-1] == "warm_last_rates"

    monkeypatch.setenv("RENDER_GIT_COMMIT", SECOND)
    steps.clear()
    call_command("prepare_start", load_release_data=True)
    assert len(_loaders(steps)) == 3
    assert ReleaseData.objects.get().revision == SECOND


@pytest.mark.usefixtures("_catalog")
def test_an_ordinary_start_loads_nothing(steps):
    call_command("prepare_start")
    assert _loaders(steps) == []
    assert not ReleaseData.objects.exists()


@pytest.mark.usefixtures("_catalog")
def test_an_unknown_release_is_loaded_each_time(steps, monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT")
    for _ in range(2):
        steps.clear()
        call_command("prepare_start", load_release_data=True)
        assert len(_loaders(steps)) == 3
    assert not ReleaseData.objects.exists()


def test_a_database_without_a_catalog_is_never_filled(steps):
    with pytest.raises(CommandError):
        call_command("prepare_start", load_release_data=True)
    assert not Country.objects.exists()


@pytest.mark.usefixtures("_catalog")
def test_a_load_that_breaks_leaves_no_mark_and_no_half(monkeypatch):
    def breaks(name, *args, **options):
        if name == "seed_story_data":
            raise CommandError("cut off")
        if name == "migrate":
            return None
        if name == "seed_reference_data":
            CountryCurrency.objects.all().delete()
            return None
        return call_command(name, *args, **options)

    monkeypatch.setattr(prepare_start, "call_command", breaks)
    before = CountryCurrency.objects.count()
    with pytest.raises(CommandError):
        call_command("prepare_start", load_release_data=True)
    assert CountryCurrency.objects.count() == before
    assert not ReleaseData.objects.exists()


@pytest.mark.usefixtures("_catalog")
@pytest.mark.parametrize("trouble", ["error", "silence"])
def test_rates_never_stop_a_start(monkeypatch, capsys, trouble):
    def rates(name, *args, **options):
        if name == "warm_last_rates":
            if trouble == "error":
                raise RuntimeError("broken")
            time.sleep(5)
        elif name != "migrate":
            call_command(name, *args, **options)

    monkeypatch.setattr(prepare_start, "call_command", rates)
    monkeypatch.setattr(prepare_start, "_RATES_SECONDS", 1)
    started = time.monotonic()
    call_command("prepare_start")

    assert time.monotonic() - started < 4
    assert "No rates were read" in capsys.readouterr().err
    assert signal.alarm(0) == 0
