#!/bin/sh
set -eu
cd "$(dirname "$0")"
npm run build
if [ -x .venv/bin/python ]; then
  .venv/bin/python -B studio.py offline
else
  python3 -B studio.py offline
fi
