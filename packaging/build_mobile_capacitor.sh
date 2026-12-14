#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${1:-$HOME/ai_remote_mobile_app}"
mkdir -p "$APP_DIR/www"
cp "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/controller-client/index.html" "$APP_DIR/www/index.html"

cd "$APP_DIR"
npm init -y >/dev/null 2>&1 || true
npm install @capacitor/core @capacitor/cli @capacitor/android @capacitor/ios
npx cap init "AI Remote Controller" "com.airemote.controller" --web-dir www

npx cap add android
npx cap add ios
echo "Android project: $APP_DIR/android (run ./gradlew assembleDebug for APK)"
echo "iOS project: $APP_DIR/ios/App/App.xcworkspace (open in Xcode on macOS for iPhone/IPA)"
