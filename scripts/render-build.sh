#!/usr/bin/env bash
set -euo pipefail

python -m pip install --upgrade pip
python -m pip install .
# The server forgets what it compiled each time it sleeps, so the code is compiled here.
python -m compileall -q --invalidation-mode checked-hash apps config integrations

if ! command -v npm >/dev/null 2>&1; then
  echo "npm is required to build the Vite frontend." >&2
  exit 1
fi

npm --prefix frontend ci
npm --prefix frontend run build
python manage.py collectstatic --noinput
