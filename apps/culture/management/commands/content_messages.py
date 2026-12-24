import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.culture.content_words import content_messages

_HEADER = 'msgid ""\nmsgstr "Content-Type: text/plain; charset=UTF-8\\n"\n'


class Command(BaseCommand):
    help = (
        "Bring locale/content up to date with the reviewed data. Run it on a freshly seeded "
        "database, translate the new entries, then run compilemessages."
    )

    def handle(self, *args, **options):
        messages = content_messages()
        entries = [
            (f"msgctxt {json.dumps(context)}\n" if context else "")
            + f'msgid {json.dumps(text, ensure_ascii=False)}\nmsgstr ""\n'
            for context, text in messages
        ]
        with TemporaryDirectory() as folder:
            template = Path(folder) / "content.pot"
            template.write_text("\n".join([_HEADER, *entries]), encoding="utf-8")
            for code, _name in settings.LANGUAGES:
                if code == settings.LANGUAGE_CODE:
                    continue
                catalogue = (
                    settings.BASE_DIR / "locale/content" / code / "LC_MESSAGES" / "django.po"
                )
                catalogue.parent.mkdir(parents=True, exist_ok=True)
                if not catalogue.exists():
                    catalogue.write_text(_HEADER, encoding="utf-8")
                for arguments in (
                    [
                        "msgmerge",
                        "--quiet",
                        "--no-fuzzy-matching",
                        "--update",
                        "--backup=none",
                        str(catalogue),
                        str(template),
                    ],
                    ["msgattrib", "--no-obsolete", f"--output-file={catalogue}", str(catalogue)],
                ):
                    subprocess.run(arguments, check=True)
        self.stdout.write(self.style.SUCCESS(f"The data has {len(messages)} texts."))
