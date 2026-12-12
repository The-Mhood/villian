#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Villian desktop packaging currently targets macOS. Run this script on a Mac." >&2
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "FFmpeg and ffprobe are required for the desktop build. Install them with: brew install ffmpeg" >&2
  exit 1
fi

TARGET="$(rustc --print host-tuple)"
if [[ "$TARGET" != "aarch64-apple-darwin" && "$TARGET" != "x86_64-apple-darwin" ]]; then
  echo "Unsupported macOS target triple: $TARGET" >&2
  exit 1
fi

PYTHON_ENV="$ROOT/backend/.desktop-venv"
mkdir -p "$ROOT/src-tauri/binaries" "$ROOT/backend/build/pyinstaller"
python3 -m venv "$PYTHON_ENV"
source "$PYTHON_ENV/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r backend/requirements-desktop.txt

rm -f "$ROOT/src-tauri/binaries/villian-api-$TARGET"
pyinstaller \
  --noconfirm \
  --clean \
  --onefile \
  --name "villian-api-$TARGET" \
  --distpath "$ROOT/src-tauri/binaries" \
  --workpath "$ROOT/backend/build/pyinstaller" \
  --specpath "$ROOT/backend/build/pyinstaller" \
  --paths "$ROOT/backend" \
  --collect-all fastapi \
  --collect-all starlette \
  --collect-all uvicorn \
  --collect-all pydantic \
  --collect-all pydantic_core \
  --collect-all openai \
  --collect-all PIL \
  --collect-all pillow_heif \
  --collect-all multipart \
  --collect-all dotenv \
  --collect-all httpx \
  --collect-all anyio \
  "$ROOT/backend/desktop_server.py"

chmod +x "$ROOT/src-tauri/binaries/villian-api-$TARGET"
npm run tauri icon src-tauri/icons/icon.svg

if [[ "${VILLIAN_DESKTOP_PREPARE_ONLY:-0}" == "1" ]]; then
  echo "Villian sidecar and icons prepared for desktop development."
  exit 0
fi

npm run tauri build -- --bundles app,dmg

APP_PATH="$ROOT/src-tauri/target/release/bundle/macos/Villian.app"
if [[ -d "$APP_PATH" ]]; then
  ditto -c -k --sequesterRsrc --keepParent "$APP_PATH" "$ROOT/src-tauri/target/release/bundle/macos/Villian.app.zip"
fi

echo "Villian macOS desktop build finished for $TARGET."
echo "DMG output: $ROOT/src-tauri/target/release/bundle/dmg"
echo "This build is unsigned and not notarized; use it for local testing only."
