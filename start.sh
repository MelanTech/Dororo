#!/usr/bin/env bash
# One-shot launcher for Dororo from a source checkout.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PYTHON="$ROOT_DIR/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
    if [[ -d "$ROOT_DIR/.venv" ]]; then
        echo "error: $PYTHON is missing or not executable." >&2
        echo "Recreate the environment with: python3 -m venv .venv" >&2
        exit 1
    fi
    PYTHON="$(command -v python3 || true)"
fi

if [[ -z "$PYTHON" ]]; then
    echo "error: Python 3.9+ not found. Install Python or create .venv first." >&2
    exit 1
fi

if ! "$PYTHON" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)"; then
    echo "error: Python 3.9+ is required, found $("$PYTHON" -V 2>&1)." >&2
    exit 1
fi

if ! "$PYTHON" -c "import PySide6" >/dev/null 2>&1; then
    echo "error: PySide6 is missing." >&2
    echo "Install it with: $PYTHON -m pip install -e '.[dev]'" >&2
    exit 1
fi

if ! "$PYTHON" -c "import live2d" >/dev/null 2>&1; then
    echo "error: live2d-py is missing or not built for this platform." >&2
    echo "On macOS it must be compiled against the official Cubism SDK 5-r.4.1; see README.md." >&2
    exit 1
fi

if ! find "$ROOT_DIR/resources/models" -name '*.model3.json' -print -quit | grep -q .; then
    echo "warning: no *.model3.json under resources/models/; the app will show an error." >&2
fi

exec "$PYTHON" "$ROOT_DIR/scripts/dev.py"
