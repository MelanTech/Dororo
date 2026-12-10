"""PyInstaller spec for the Dororo macOS application bundle."""

from __future__ import annotations

import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 - injected by PyInstaller


def _project_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else "0.1.0"


VERSION = _project_version()

datas = [
    (str(ROOT / "resources" / "models"), "resources/models"),
    (str(ROOT / "resources" / "animations"), "resources/animations"),
    (str(ROOT / "resources" / "actions"), "resources/actions"),
    (str(ROOT / "resources" / "action-map.json"), "resources"),
    (str(ROOT / "src" / "dororo" / "resources"), "dororo/resources"),
    (str(ROOT / "src" / "dororo" / "ui" / "styles"), "dororo/ui/styles"),
    (str(ROOT / "src" / "dororo" / "animation" / "schemas"), "dororo/animation/schemas"),
    (
        str(ROOT / "src" / "dororo" / "platform" / "native" / "libdororo_window_constraints.dylib"),
        "dororo/platform/native",
    ),
]

datas += collect_data_files("live2d", includes=["v3/FrameworkShaders/*"])

hiddenimports = [
    "live2d.v3",
    "qfluentwidgets",
    "qfluentwidgets.common",
    "qfluentwidgets.components",
    "qfluentwidgets.window",
    "keyring.backends.macOS",
    "objc",
    "Cocoa",
    "Quartz",
]

app = Analysis(
    [str(ROOT / "scripts" / "dev.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "ruff"],
    noarchive=False,
)

pyz = PYZ(app.pure)

exe = EXE(
    pyz,
    app.scripts,
    [],
    exclude_binaries=True,
    name="Dororo",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    app.binaries,
    app.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Dororo",
)

bundle = BUNDLE(
    coll,
    name="Dororo.app",
    icon=str(ROOT / "src" / "dororo" / "resources" / "icons" / "dororo_application_macos.png"),
    bundle_identifier="dev.dororo.desktop-pet",
    version=VERSION,
    info_plist={
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "11.0",
        "NSRequiresAquaSystemAppearance": False,
    },
)
