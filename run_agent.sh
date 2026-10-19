#!/usr/bin/env bash
# Huberman Lab Atlas - launcher for macOS / Linux
set -e
cd "$(dirname "$0")"

echo
echo "  Huberman Lab Atlas"
echo "  ------------------"
echo

PY=$(command -v python3 || command -v python || true)
if [ -z "$PY" ]; then
  echo "  Python 3.9+ not found. Install it, then re-run this script."
  exit 1
fi

if ! "$PY" -c "import fastembed, numpy" >/dev/null 2>&1; then
  echo "  Installing dependencies (first run only)..."
  "$PY" -m pip install -r requirements.txt --quiet
  echo
fi

exec "$PY" huberman_agent.py
