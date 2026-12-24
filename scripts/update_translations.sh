#!/usr/bin/env bash
# Bring the interface catalogues up to date with the code and compile every catalogue.
#
#   scripts/update_translations.sh           after changing any text on a page
#   scripts/update_translations.sh --check   fail when somebody forgot to do that
#
# Texts from the reviewed data live in locale/content: run "python manage.py content_messages"
# on a freshly seeded database after changing them. GNU gettext has to be installed.
set -euo pipefail
cd "$(dirname "$0")/.."

catalogue=locale/uk/LC_MESSAGES/django.po
before=$(mktemp)
trap 'rm -f "$before"' EXIT
cp "$catalogue" "$before"

python manage.py makemessages --locale uk --no-location --no-obsolete \
  --ignore "templates/design*" --ignore "*/tests/*" --ignore node_modules \
  --ignore frontend --ignore scripts --ignore "locale/content/*" --ignore staticfiles

if [[ "${1:-}" == "--check" ]]; then
  # Versions of gettext order the texts differently, and the date changes on every run.
  texts() { msgcat --sort-output --no-wrap - | grep -v '^"POT-Creation-Date'; }
  diff --unified <(texts < "$before") <(texts < "$catalogue")
fi

for folder in locale/uk locale/content/uk; do
  msgfmt --check-format --output-file="$folder/LC_MESSAGES/django.mo" "$folder/LC_MESSAGES/django.po"
done
