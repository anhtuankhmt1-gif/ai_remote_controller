#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$ROOT_DIR/installer_dist/bundle"
rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR/relay-server" "$DIST_DIR/host-agent" "$DIST_DIR/controller-client" "$DIST_DIR/packaging"

cp "$ROOT_DIR/relay-server/package.json" "$ROOT_DIR/relay-server/server.js" "$DIST_DIR/relay-server/"
cp "$ROOT_DIR/host-agent/agent.py" "$ROOT_DIR/host-agent/ai_executor.py" "$ROOT_DIR/host-agent/config.example.json" "$ROOT_DIR/host-agent/requirements.txt" "$DIST_DIR/host-agent/"
cp "$ROOT_DIR/controller-client/index.html" "$DIST_DIR/controller-client/"
cp "$ROOT_DIR/packaging/build_windows_exe.bat" "$ROOT_DIR/packaging/setup_windows.iss" "$ROOT_DIR/packaging/build_mobile_capacitor.sh" "$DIST_DIR/packaging/"

if command -v pyinstaller >/dev/null 2>&1; then
  (cd "$ROOT_DIR/host-agent" && pyinstaller --onefile --noconsole --name AIRemoteHost agent.py && cp dist/AIRemoteHost* "$DIST_DIR/host-agent/" 2>/dev/null || true)
fi

tar -czf "$ROOT_DIR/installer_dist/AI_Remote_Controller_v3.0.tar.gz" -C "$ROOT_DIR/installer_dist" bundle
echo "Packaged archive ready at $ROOT_DIR/installer_dist/AI_Remote_Controller_v3.0.tar.gz"
