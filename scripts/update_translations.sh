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

python manage.py makemessages --locale uk --no-location --no-obsolete \
  --ignore "templates/design*" --ignore "*/tests/*" --ignore node_modules \
  --ignore frontend --ignore scripts --ignore "locale/content/*" --ignore staticfiles

if [[ "${1:-}" == "--check" ]]; then
  # The date of the last run changes on its own and says nothing about the texts.
  git diff --exit-code --ignore-matching-lines='^"POT-Creation-Date' -- locale/uk
fi

for folder in locale/uk locale/content/uk; do
  msgfmt --check-format --output-file="$folder/LC_MESSAGES/django.mo" "$folder/LC_MESSAGES/django.po"
done
