#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
BACKEND_LABEL="com.codebuddy.tenderai.backend"
FRONTEND_LABEL="com.codebuddy.tenderai.frontend"
BACKEND_PLIST="$LAUNCH_AGENTS_DIR/$BACKEND_LABEL.plist"
FRONTEND_PLIST="$LAUNCH_AGENTS_DIR/$FRONTEND_LABEL.plist"
UID_VALUE="$(id -u)"

bootout() {
  local plist="$1"
  launchctl bootout "gui/$UID_VALUE" "$plist" >/dev/null 2>&1 || true
}

bootout "$BACKEND_PLIST"
bootout "$FRONTEND_PLIST"

echo "dev services stopped"
