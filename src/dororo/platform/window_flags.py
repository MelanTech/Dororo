"""Native window collection-behavior control without rebuilding the Qt window."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QWidget


def set_window_show_on_all_spaces(window: QWidget, enabled: bool) -> bool:
    """Toggle whether a window appears on every macOS Space (virtual desktop)."""
    if sys.platform == "darwin":
        return _set_macos_show_on_all_spaces(window, enabled)
    return False


def _set_macos_show_on_all_spaces(window: QWidget, enabled: bool) -> bool:
    try:
        import objc
        from AppKit import NSWindowCollectionBehaviorCanJoinAllSpaces

        view = objc.objc_object(c_void_p=int(window.winId()))
        native_window = view.window()
        behavior = native_window.collectionBehavior()
        if enabled:
            behavior |= NSWindowCollectionBehaviorCanJoinAllSpaces
        else:
            behavior &= ~NSWindowCollectionBehaviorCanJoinAllSpaces
        native_window.setCollectionBehavior_(behavior)
    except Exception:
        return False
    return True
