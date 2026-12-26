#!/bin/sh
# Run every Python test in parts at the same time, each with its own database and its own cache.
#
# One after another they take 11 minutes on a quick runner and 19 on a slow one.
set -eu

parts=${1:-3}
logs=$(mktemp -d)
# The same places and names as in the pytest settings of pyproject.toml.
find apps config integrations \( -name 'test_*.py' -o -name '*_tests.py' \) | sort > "$logs/files"

running=""
part=1
while [ "$part" -le "$parts" ]; do
  awk -v part="$part" -v parts="$parts" 'NR % parts == part - 1' "$logs/files" > "$logs/files-$part"
  (
    export DATABASE_URL="${DATABASE_URL}_$part" CACHE_URL="${CACHE_URL%/*}/$part"
    xargs pytest -q -p no:cacheprovider < "$logs/files-$part" > "$logs/part-$part" 2>&1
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
exit "$failed"
