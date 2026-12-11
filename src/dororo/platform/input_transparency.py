"""Native mouse-input transparency without rebuilding a Qt OpenGL window."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget


def is_right_mouse_button_down() -> bool:
    """Read the held button even when native input passes through the window."""
    if sys.platform == "darwin":
        from AppKit import NSEvent

        return bool(NSEvent.pressedMouseButtons() & (1 << 1))
    if sys.platform == "win32":
        import ctypes

        user32 = ctypes.windll.user32
        sm_swapbutton = 23
        vk_lbutton = 0x01
        vk_rbutton = 0x02
        button = vk_lbutton if user32.GetSystemMetrics(sm_swapbutton) else vk_rbutton
        return bool(user32.GetAsyncKeyState(button) & 0x8000)
    return bool(QGuiApplication.mouseButtons() & Qt.MouseButton.RightButton)


def set_window_ignores_mouse_events(window: QWidget, enabled: bool) -> bool:
    """Set native whole-window mouse transparency without recreating its OpenGL context."""
    if sys.platform == "darwin":
        return _set_macos_mouse_transparency(window, enabled)
    if sys.platform == "win32":
        return _set_windows_mouse_transparency(window, enabled)
    return False


def _set_macos_mouse_transparency(window: QWidget, enabled: bool) -> bool:
    try:
        import objc

        view = objc.objc_object(c_void_p=int(window.winId()))
        native_window = view.window()
        native_window.setIgnoresMouseEvents_(enabled)
    except Exception:
        return False
    return True


def _set_windows_mouse_transparency(window: QWidget, enabled: bool) -> bool:
    try:
        import ctypes

        user32 = ctypes.windll.user32
        get_window_long = user32.GetWindowLongPtrW
        set_window_long = user32.SetWindowLongPtrW
        get_window_long.restype = ctypes.c_ssize_t
        set_window_long.restype = ctypes.c_ssize_t

        g_wl_exstyle = -20
        ws_ex_transparent = 0x00000020
        window_id = ctypes.c_void_p(int(window.winId()))
        style = int(get_window_long(window_id, g_wl_exstyle))
        updated_style = style | ws_ex_transparent if enabled else style & ~ws_ex_transparent
        if updated_style != style:
            set_window_long(window_id, g_wl_exstyle, updated_style)
    except Exception:
        return False
    return True
