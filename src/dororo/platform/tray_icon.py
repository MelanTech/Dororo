"""Platform-aware system tray icon resources."""

from __future__ import annotations

import sys

from PySide6.QtGui import QIcon

from dororo.resources import icon_path

_WINDOWS_ICON_PATH = icon_path("dororo_tray_windows.png")
_MACOS_APPLICATION_ICON_PATH = icon_path("dororo_application_macos.png")
_MACOS_TEMPLATE_PATH = icon_path("dororo_tray_template.png")


def create_application_icon() -> QIcon:
    """Return the platform-appropriate colored icon for app windows and the Dock."""
    path = _MACOS_APPLICATION_ICON_PATH if sys.platform == "darwin" else _WINDOWS_ICON_PATH
    return QIcon(str(path))


def create_tray_icon() -> QIcon:
    """Return the original colored icon or a macOS-tintable silhouette."""
    path = _MACOS_TEMPLATE_PATH if sys.platform == "darwin" else _WINDOWS_ICON_PATH
    icon = QIcon(str(path))
    if sys.platform == "darwin":
        icon.setIsMask(True)
    return icon
