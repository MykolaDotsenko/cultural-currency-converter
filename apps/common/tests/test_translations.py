"""No page may be half translated: a missing text, form or value stops the build."""

from __future__ import annotations

import json
import re
from typing import Any

import polib
import pytest
from django.conf import settings
from django.core.management import call_command
from django.test import Client
from django.utils.translation import ngettext, override

from apps.culture.content_words import content_messages

FOLDERS = ("locale/uk", "locale/content/uk")
_VALUE = re.compile(r"%\(\w+\)[sd]")
_LETTER = re.compile("[\u0400-\u04ff]")


def _catalogue(folder: str, ending: str):
    read = polib.pofile if ending == "po" else polib.mofile
    return read(str(settings.BASE_DIR / folder / "LC_MESSAGES" / f"django.{ending}"))


def _key(entry) -> tuple[str, str]:
    return entry.msgctxt or "", entry.msgid


def _texts(entry) -> list[str]:
    return list(entry.msgstr_plural.values()) if entry.msgid_plural else [entry.msgstr]


@pytest.mark.parametrize("folder", FOLDERS)
def test_every_text_has_a_reviewed_translation(folder):
    left = [entry.msgid for entry in _catalogue(folder, "po") if not all(_texts(entry))]
    guessed = [entry.msgid for entry in _catalogue(folder, "po") if entry.fuzzy]

    assert not left
    # gettext marks a guess it made from a similar text. A person has to read it first.
    assert not guessed


@pytest.mark.parametrize("folder", FOLDERS)
def test_a_translation_keeps_every_value_and_has_every_plural_form(folder):
    for entry in _catalogue(folder, "po"):
        values = set(_VALUE.findall(entry.msgid_plural or entry.msgid))
        for text in _texts(entry):
            assert set(_VALUE.findall(text)) == values, entry.msgid
        if entry.msgid_plural:
            assert len(entry.msgstr_plural) == 3, entry.msgid


@pytest.mark.parametrize("folder", FOLDERS)
def test_the_compiled_catalogue_is_the_current_one(folder):
    """The deployment has no gettext, so the compiled file is part of the repository."""

    written = {_key(entry): _texts(entry) for entry in _catalogue(folder, "po")}
    compiled = {_key(entry): _texts(entry) for entry in _catalogue(folder, "mo")}

    assert compiled == written, "Run scripts/update_translations.sh"


@pytest.mark.django_db
def test_every_text_from_the_data_is_translated():
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)
    known = {_key(entry) for entry in _catalogue("locale/content/uk", "po")}

    missing = [message for message in content_messages() if message not in known]

    assert not missing, "Run python manage.py content_messages and translate the new texts"


def test_ukrainian_counts_use_three_forms():
    with override("uk"):
        said = [
            ngettext("%(count)s day", "%(count)s days", count) % {"count": count}
            for count in (1, 2, 5, 11, 21, 22, 112)
        ]

    assert said == ["1 день", "2 дні", "5 днів", "11 днів", "21 день", "22 дні", "112 днів"]


def test_long_texts_are_really_in_ukrainian():
    """A sentence copied over in English would pass every other check."""

    copied = [
        entry.msgid
        for folder in FOLDERS
        for entry in _catalogue(folder, "po")
        if len(re.findall("[a-z]{2,}", _VALUE.sub("", entry.msgid))) >= 5
        and not all(_LETTER.search(text) for text in _texts(entry))
    ]

    assert not copied


@pytest.mark.django_db
def test_browser_texts_travel_with_a_ukrainian_page(client: Client, settings: Any) -> None:
    settings.VITE_DEV_SERVER_ENABLED = True
    page = client.get("/uk/how-it-works/").content.decode()
    found = re.search(r'<script id="browser-messages" type="application/json">(.*?)</script>', page)
    assert found
    assert json.loads(found[1])["AI explanation ready."] == "Пояснення від ШІ готове."
    assert "browser-messages" not in client.get("/how-it-works/").content.decode()
