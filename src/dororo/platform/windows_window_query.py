"""Windows external-window queries backed by Win32 APIs."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from PySide6.QtWidgets import QWidget

from dororo.behavior.constants import WindowAttachmentConstants
from dororo.platform.window_query import ExternalWindow, WindowBounds


class _Rect(ctypes.Structure):
    _fields_ = (
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    )


class _MonitorInfo(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _Rect),
        ("rcWork", _Rect),
        ("dwFlags", wintypes.DWORD),
    )


class WindowsWindowQueryService:
    """Enumerate eligible top-level Windows windows without extra dependencies."""

    _WS_CHILD = 0x40000000
    _WS_EX_TOOLWINDOW = 0x00000080
    _GWL_STYLE = -16
    _GWL_EXSTYLE = -20
    _DWMWA_CLOAKED = 14
    _MONITOR_DEFAULTTONEAREST = 2

    def __init__(self, window: QWidget) -> None:
        self._own_window_id = int(window.winId())
        self._current_process_id = os.getpid()
        self._user32 = ctypes.windll.user32
        self._dwmapi = ctypes.windll.dwmapi

    def list_windows(self) -> list[ExternalWindow]:
        """Return eligible visible windows in front-to-back enumeration order."""
        windows: list[ExternalWindow] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, _):
            window = self._build_window(hwnd, len(windows))
            if window is not None:
                windows.append(window)
            return True

        self._user32.EnumWindows(callback, 0)
        return windows

    def get_window(self, window_id: int) -> ExternalWindow | None:
        """Return one current window without retaining stale native handles."""
        hwnd = wintypes.HWND(window_id)
        return self._build_window(hwnd, 0)

    def window_exists(self, window_id: int) -> bool:
        """Return whether a Win32 top-level handle still exists."""
        return bool(self._user32.IsWindow(wintypes.HWND(window_id)))

    def _build_window(
        self,
        hwnd: wintypes.HWND,
        top_index: int,
    ) -> ExternalWindow | None:
        if not hwnd or int(hwnd) == self._own_window_id or not self._user32.IsWindowVisible(hwnd):
            return None

        process_id = wintypes.DWORD()
        self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        if process_id.value == self._current_process_id:
            return None

        style = self._user32.GetWindowLongW(hwnd, self._GWL_STYLE)
        extended_style = self._user32.GetWindowLongW(hwnd, self._GWL_EXSTYLE)
        if style & self._WS_CHILD or extended_style & self._WS_EX_TOOLWINDOW:
            return None
        if self._is_cloaked(hwnd):
            return None

        rect = _Rect()
        if not self._user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        bounds = WindowBounds(
            rect.left,
            rect.top,
            rect.right - rect.left,
            rect.bottom - rect.top,
        )
        if (
            bounds.width < WindowAttachmentConstants.MINIMUM_TARGET_SIZE
            or bounds.height < WindowAttachmentConstants.MINIMUM_TARGET_SIZE
        ):
            return None

        return ExternalWindow(
            window_id=int(hwnd),
            process_id=process_id.value,
            title=self._title(hwnd),
            owner="",
            bounds=bounds,
            minimized=bool(self._user32.IsIconic(hwnd)),
            maximized=bool(self._user32.IsZoomed(hwnd)),
            fullscreen=self._is_fullscreen(hwnd, bounds),
            top_index=top_index,
        )

    def _is_cloaked(self, hwnd: wintypes.HWND) -> bool:
        cloaked = wintypes.DWORD()
        result = self._dwmapi.DwmGetWindowAttribute(
            hwnd,
            self._DWMWA_CLOAKED,
            ctypes.byref(cloaked),
            ctypes.sizeof(cloaked),
        )
        return result == 0 and bool(cloaked.value)

    def _is_fullscreen(self, hwnd: wintypes.HWND, bounds: WindowBounds) -> bool:
        monitor = self._user32.MonitorFromWindow(hwnd, self._MONITOR_DEFAULTTONEAREST)
        if not monitor:
            return False
        info = _MonitorInfo(cbSize=ctypes.sizeof(_MonitorInfo))
        if not self._user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return False
        monitor_rect = info.rcMonitor
        return (
            bounds.x <= monitor_rect.left
            and bounds.y <= monitor_rect.top
            and bounds.right >= monitor_rect.right
            and bounds.bottom >= monitor_rect.bottom
        )

    def _title(self, hwnd: wintypes.HWND) -> str:
        length = self._user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buffer = ctypes.create_unicode_buffer(length + 1)
        self._user32.GetWindowTextW(hwnd, buffer, len(buffer))
        return buffer.value
