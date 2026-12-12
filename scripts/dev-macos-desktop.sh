#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VILLIAN_DESKTOP_PREPARE_ONLY=1 bash scripts/build-macos-desktop.sh
npm run tauri dev
