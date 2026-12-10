"""Native window-constraint adjustments for desktop-pet placement."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QWidget

_NATIVE_LIBRARY_PATH = Path(__file__).with_name("native") / "libdororo_window_constraints.dylib"
_NATIVE_LIBRARY = None
_ALLOW_WINDOW_OFFSCREEN = None


def allow_window_offscreen(window: QWidget) -> bool:
    """Override AppKit's screen-clamping callback for the pet NSWindow."""
    if sys.platform != "darwin":
        return False

    try:
        native_window = _native_window(window)
        if native_window is None:
            return False
        allow_offscreen = _allow_window_offscreen_function()
        if allow_offscreen is None:
            return False
        allow_offscreen(_native_object_pointer(native_window))
    except Exception:
        return False
    return True


def _native_window(window: QWidget) -> Any | None:
    import objc

    view = objc.objc_object(c_void_p=int(window.winId()))
    return view.window()


def move_window_to(window: QWidget, position: QPoint) -> None:
    """Move through Qt after native screen and Space constraints are disabled."""
    window.move(position)


def _allow_window_offscreen_function():
    global _NATIVE_LIBRARY, _ALLOW_WINDOW_OFFSCREEN
    if _ALLOW_WINDOW_OFFSCREEN is not None:
        return _ALLOW_WINDOW_OFFSCREEN
    if not _NATIVE_LIBRARY_PATH.is_file():
        return None

    _NATIVE_LIBRARY = ctypes.CDLL(str(_NATIVE_LIBRARY_PATH))
    function = _NATIVE_LIBRARY.dororo_allow_window_offscreen
    function.argtypes = (ctypes.c_void_p,)
    function.restype = None
    _ALLOW_WINDOW_OFFSCREEN = function
    return function


def _native_object_pointer(native_object: Any) -> int | None:
    capsule = native_object.__cobject__()
    python_api = ctypes.pythonapi
    python_api.PyCapsule_GetPointer.argtypes = (ctypes.py_object, ctypes.c_char_p)
    python_api.PyCapsule_GetPointer.restype = ctypes.c_void_p
    return python_api.PyCapsule_GetPointer(capsule, b"objc.__object__")
