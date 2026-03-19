#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$ROOT_DIR/.runtime"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
BACKEND_LABEL="com.codebuddy.tenderai.backend"
FRONTEND_LABEL="com.codebuddy.tenderai.frontend"
BACKEND_PLIST="$LAUNCH_AGENTS_DIR/$BACKEND_LABEL.plist"
FRONTEND_PLIST="$LAUNCH_AGENTS_DIR/$FRONTEND_LABEL.plist"
UID_VALUE="$(id -u)"

mkdir -p "$RUNTIME_DIR" "$LAUNCH_AGENTS_DIR"

write_backend_plist() {
  cat >"$BACKEND_PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$BACKEND_LABEL</string>
  <key>WorkingDirectory</key>
  <string>$ROOT_DIR/backend</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string>
    <string>-lc</string>
    <string>python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$RUNTIME_DIR/backend.log</string>
  <key>StandardErrorPath</key>
  <string>$RUNTIME_DIR/backend.log</string>
</dict>
</plist>
PLIST
}

write_frontend_plist() {
  cat >"$FRONTEND_PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$FRONTEND_LABEL</string>
  <key>WorkingDirectory</key>
  <string>$ROOT_DIR/frontend</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string>
    <string>-lc</string>
    <string>npm run dev -- --host 127.0.0.1 --port 5175</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$RUNTIME_DIR/frontend.log</string>
  <key>StandardErrorPath</key>
  <string>$RUNTIME_DIR/frontend.log</string>
</dict>
</plist>
PLIST
}

restart_label() {
  local label="$1"
  local plist="$2"
  launchctl bootout "gui/$UID_VALUE" "$plist" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$UID_VALUE" "$plist"
  launchctl kickstart -k "gui/$UID_VALUE/$label"
}

wait_http() {
  local url="$1"
  local name="$2"
  local attempts="${3:-30}"
  for ((i=1; i<=attempts; i++)); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      echo "$name ready: $url"
      return 0
    fi
    sleep 1
  done
  echo "$name failed to start: $url"
  return 1
}

write_backend_plist
write_frontend_plist
restart_label "$BACKEND_LABEL" "$BACKEND_PLIST"
restart_label "$FRONTEND_LABEL" "$FRONTEND_PLIST"

wait_http "http://127.0.0.1:8000/health" "backend"
wait_http "http://127.0.0.1:5175" "frontend"

echo
echo "frontend: http://127.0.0.1:5175"
echo "backend:  http://127.0.0.1:8000/health"
