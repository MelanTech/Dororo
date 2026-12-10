#!/usr/bin/env bash
# Build Dororo.app with PyInstaller and package it into a DMG.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON="$ROOT_DIR/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
    echo "error: $PYTHON is missing. Create .venv and install dependencies first." >&2
    exit 1
fi

if ! "$PYTHON" -c "import PyInstaller" >/dev/null 2>&1; then
    echo "error: PyInstaller is not installed in .venv." >&2
    echo "Install it with: $PYTHON -m pip install pyinstaller" >&2
    exit 1
fi

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "error: DMG packaging is macOS only." >&2
    exit 1
fi

if [[ "$(uname -m)" != "arm64" ]]; then
    echo "error: this project currently bundles an arm64 Live2D runtime and native helper." >&2
    exit 1
fi

if ! find "$ROOT_DIR/resources/models" -name '*.model3.json' -print -quit | grep -q .; then
    echo "error: no *.model3.json under resources/models/; the packaged app would show an error." >&2
    exit 1
fi

BUILD_DIR="$ROOT_DIR/build/pyinstaller"
DIST_DIR="$ROOT_DIR/dist"
APP_PATH="$DIST_DIR/Dororo.app"
VERSION="$("$PYTHON" -c "import re, pathlib; text = pathlib.Path('pyproject.toml').read_text(); print(re.search(r'^version\\s*=\\s*\"([^\"]+)\"', text, re.M).group(1))")"
DMG_PATH="$DIST_DIR/Dororo-$VERSION-arm64.dmg"

echo "==> Building Dororo.app"
"$PYTHON" -m PyInstaller \
    --noconfirm \
    --clean \
    --distpath "$DIST_DIR" \
    --workpath "$BUILD_DIR" \
    "$ROOT_DIR/packaging/dororo.spec"

if [[ ! -d "$APP_PATH" ]]; then
    echo "error: PyInstaller did not produce $APP_PATH" >&2
    exit 1
fi

echo "==> Ad-hoc signing"
codesign --force --deep --sign - "$APP_PATH"

STAGING_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGING_DIR"' EXIT

echo "==> Staging DMG contents"
cp -R "$APP_PATH" "$STAGING_DIR/Dororo.app"
ln -s /Applications "$STAGING_DIR/Applications"

echo "==> Creating $DMG_PATH"
hdiutil create \
    -volname "Dororo" \
    -srcfolder "$STAGING_DIR" \
    -ov \
    -format UDZO \
    "$DMG_PATH"

echo "Done: $DMG_PATH"
