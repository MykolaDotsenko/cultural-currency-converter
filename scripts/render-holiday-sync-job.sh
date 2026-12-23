#!/usr/bin/env bash
set -euo pipefail

if [[ "${HOLIDAY_SYNC_SCHEDULER_APPROVED:-}" != "true" ]]; then
  echo "Holiday sync scheduler not approved." >&2
  exit 78
fi

# The calendar comes with the release, so this contacts no other service. It fails with the
# names of the countries that have no list for this year or, from October, for the next one.
python manage.py audit_persistence --require-postgresql >/dev/null
python manage.py check_reference_catalog >/dev/null
exec python manage.py sync_public_holidays
