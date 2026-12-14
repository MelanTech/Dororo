# Dororo V2

Minimal PySide6 desktop-pet foundation using `live2d-py`.

The current module boundaries and dependency rules are documented in
[`docs/architecture.md`](docs/architecture.md).

## Current Features

- Switch between local Cubism models in [Settings → Skins](docs/skins.md).
- Updates Live2D gaze toward the system cursor.
- Drags the window with the left mouse button.
- Resizes the window with the mouse wheel.
- Plays versioned `doroanim` clips with layered state machines and Cubism physics.
- Runs configurable calm, lively, or playful ambient activities with smooth steering.
- Snaps the dragged window to nearby usable screen edges.
- Lets clicks pass through transparent model-background pixels while preserving model interaction.
- Toggles a floating toolbar with the middle mouse button or the tray menu.
- Provides toolbar actions for always-on-top, mouse-follow, chat, settings, and exit.

## Run Locally

One-shot launcher from the project root:

```bash
./start.sh
```

It reuses `.venv`, checks the Python version and runtime dependencies, warns when no
Live2D model is present, and then runs `scripts/dev.py`.

Manual equivalent:

```bash
cd /path/to/DororoV2
source .venv/bin/activate
python scripts/dev.py
```

## Development Checks

Install development tools with:

```bash
python -m pip install -e ".[dev]"
```

Run the required checks before submitting changes:

```bash
ruff check src tests
python -m compileall -q src tests
python -m unittest discover -s tests -v
```

`resources/models/` is intentionally ignored by Git. Add a Cubism 3+ model directory
containing its `*.model3.json` file before launching.

## macOS Live2D Build

The current `.venv` contains a locally compiled `live2d-py 0.7.0.4` for Apple Silicon.
It was built with the official Cubism SDK for Native `5-r.4.1` Core and Framework.

The public PyPI source package does not include Cubism Core, so `pip install live2d-py`
alone cannot build the macOS renderer. A rebuild needs:

1. An officially downloaded Cubism SDK for Native `5-r.4.1` package.
2. Its `Core/` and `Framework/` copied into the live2d-py source build tree.
3. A CMake build installed into the active virtual environment.

`5-r.5` is not currently compatible with the upstream live2d-py C++ wrapper. The
application starts with a visible error message if the local runtime or model is absent.

## Build a DMG

`scripts/build_dmg.sh` produces `dist/Dororo.app` and a drag-to-install
`dist/Dororo-<version>-arm64.dmg`:

```bash
python -m pip install pyinstaller
./scripts/build_dmg.sh
```

The script requires macOS arm64, a populated `resources/models/`, and the compiled
`live2d-py` runtime described above. It bundles `resources/models`,
`resources/animations`, package data (QSS, icons, JSON schemas), the native window
helper, and the Cubism shader directory. The result is ad-hoc signed, so testers
must right-click the app and choose Open the first time, or clear the quarantine
flag:

```bash
xattr -dr com.apple.quarantine /Applications/Dororo.app
```

For distribution beyond your own machines, sign with an Apple Developer ID and
notarize the DMG:

```bash
codesign --force --deep --options runtime \
  --sign "Developer ID Application: Your Name (TEAMID)" dist/Dororo.app
xcrun notarytool submit dist/Dororo-0.1.0-arm64.dmg \
  --keychain-profile "notary-profile" --wait
xcrun stapler staple dist/Dororo-0.1.0-arm64.dmg
```

## Animation Resources

The runtime consumes only `*.doroanim.json` clips referenced by an animation-pack
manifest. Models live under `resources/models/`, while their animation packages live
separately under `resources/animations/<model-name>/`. Cubism and Godot resources are
converted offline. The format and migration commands are documented in
[`docs/animation-format.md`](docs/animation-format.md).

## License

Dororo V2's own source code is licensed under the GNU General Public License,
version 3 only (GPL-3.0-only). See [LICENSE](LICENSE). Existing copyright
notices remain in effect.

Third-party components and assets remain under their respective licenses.
The proprietary Live2D Cubism Core is subject to its own license terms.
Redistribution rights for the existing macOS DMG are still to be verified.
