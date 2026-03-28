#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[regression] running fixture and workflow contract tests..."

if [[ -x "$ROOT_DIR/backend/.venv/bin/pytest" ]]; then
  PYTEST_BIN="$ROOT_DIR/backend/.venv/bin/pytest"
elif command -v pytest >/dev/null 2>&1; then
  PYTEST_BIN="pytest"
elif python3 -m pytest --version >/dev/null 2>&1; then
  PYTEST_BIN="python3 -m pytest"
else
  echo "[regression] pytest not found"
  exit 1
fi

eval "$PYTEST_BIN tests/regressions -q"
