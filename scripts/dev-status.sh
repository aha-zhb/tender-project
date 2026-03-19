#!/usr/bin/env bash
set -euo pipefail

BACKEND_LABEL="com.codebuddy.tenderai.backend"
FRONTEND_LABEL="com.codebuddy.tenderai.frontend"
UID_VALUE="$(id -u)"

check_label() {
  local label="$1"
  local name="$2"
  if launchctl print "gui/$UID_VALUE/$label" >/dev/null 2>&1; then
    echo "$name: running"
  else
    echo "$name: stopped"
  fi
}

check_http() {
  local url="$1"
  local name="$2"
  if curl -fsS "$url" >/dev/null 2>&1; then
    echo "$name http: ok ($url)"
  else
    echo "$name http: down ($url)"
  fi
}

check_label "$BACKEND_LABEL" "backend"
check_label "$FRONTEND_LABEL" "frontend"
check_http "http://127.0.0.1:8000/health" "backend"
check_http "http://127.0.0.1:5175" "frontend"
