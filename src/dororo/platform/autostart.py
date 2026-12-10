"""Best-effort platform login-start integration."""

from __future__ import annotations

import os
import plistlib
import sys
from pathlib import Path

APP_NAME = "Dororo"
MACOS_LAUNCH_AGENT_ID = "dev.dororo.desktop-pet"
WINDOWS_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_auto_start_enabled(enabled: bool) -> bool:
    """Enable or disable login startup for the current platform."""
    if sys.platform == "darwin":
        return _set_macos_auto_start(enabled)
    if sys.platform == "win32":
        return _set_windows_auto_start(enabled)
    return False


def _command_arguments() -> list[str]:
    """Return a stable command suitable for re-launching this app."""
    if getattr(sys, "frozen", False):
        return [sys.executable]

    script = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else None
    if script is not None and script.exists() and script.name != "-m":
        return [sys.executable, str(script)]
    return [sys.executable, "-m", "dororo"]


def _set_macos_auto_start(enabled: bool) -> bool:
    path = Path.home() / "Library" / "LaunchAgents" / f"{MACOS_LAUNCH_AGENT_ID}.plist"
    try:
        if not enabled:
            if path.exists():
                path.unlink()
            return True

        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "Label": MACOS_LAUNCH_AGENT_ID,
            "ProgramArguments": _command_arguments(),
            "RunAtLoad": True,
            "KeepAlive": False,
            "WorkingDirectory": str(Path.cwd()),
            "EnvironmentVariables": {
                "PATH": os.environ.get("PATH", ""),
            },
        }
        with path.open("wb") as file:
            plistlib.dump(payload, file)
        return True
    except Exception:
        return False


def _set_windows_auto_start(enabled: bool) -> bool:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            WINDOWS_RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                command = " ".join(f'"{part}"' for part in _command_arguments())
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
