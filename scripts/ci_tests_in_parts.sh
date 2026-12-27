#!/bin/sh
# Run every Python test in parts at the same time, each with its own database and its own cache.
#
# One after another they take 11 minutes on a quick runner and more than 20 on a slow one.
# The second argument "coverage" also measures what the tests reach, and the parts are then joined.
set -eu

parts=${1:-3}
runner=pytest
if [ "${2:-}" = coverage ]; then
  runner="coverage run --parallel-mode -m pytest"
  coverage erase
fi
logs=$(mktemp -d)
# The same places and names as in the pytest settings of pyproject.toml.
find apps config integrations \( -name 'test_*.py' -o -name '*_tests.py' \) | sort > "$logs/files"

running=""
part=1
while [ "$part" -le "$parts" ]; do
  awk -v part="$part" -v parts="$parts" 'NR % parts == part - 1' "$logs/files" > "$logs/files-$part"
  (
    # Without an address the tests use SQLite and a cache in memory, which no two processes share.
    [ -z "${DATABASE_URL:-}" ] || export DATABASE_URL="${DATABASE_URL}_$part"
    [ -z "${CACHE_URL:-}" ] || export CACHE_URL="${CACHE_URL%/*}/$part"
    # shellcheck disable=SC2086
    xargs $runner -q -p no:cacheprovider < "$logs/files-$part" > "$logs/part-$part" 2>&1
  ) &
  running="$running $!"
  part=$((part + 1))
done

failed=0
part=1
for process in $running; do
  wait "$process" || failed=1
  echo "== Part $part of $parts, $(wc -l < "$logs/files-$part") files"
  cat "$logs/part-$part"
  part=$((part + 1))
done
if [ "${2:-}" = coverage ]; then
  coverage combine -q
  coverage report || failed=1
fi
exit "$failed"
