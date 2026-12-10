"""Native always-on-top control without rebuilding the Qt OpenGL window."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QWidget


def set_window_always_on_top(window: QWidget, enabled: bool) -> bool:
    """Set the macOS NSWindow level while preserving the active OpenGL context."""
    if sys.platform != "darwin":
        return False

    try:
        import objc
        from AppKit import NSFloatingWindowLevel, NSNormalWindowLevel

        view = objc.objc_object(c_void_p=int(window.winId()))
        native_window = view.window()
        native_window.setLevel_(NSFloatingWindowLevel if enabled else NSNormalWindowLevel)
    except Exception:
        return False
    return True
