"""Unified platform capabilities bound to the desktop-pet window."""

from __future__ import annotations

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QWidget

from dororo.platform.input_transparency import set_window_ignores_mouse_events
from dororo.platform.window_attachment_native import (
    WindowAttachmentNative,
    create_window_attachment_native,
)
from dororo.platform.window_constraints import allow_window_offscreen, move_window_to
from dororo.platform.window_flags import set_window_show_on_all_spaces
from dororo.platform.window_level import set_window_always_on_top
from dororo.platform.window_query import WindowQueryService, create_window_query_service


class WindowPlatform:
    """Expose platform-specific window operations through one stable boundary."""

    def __init__(self, window: QWidget) -> None:
        self._window = window
        self.window_query: WindowQueryService = create_window_query_service(window)
        self.window_attachment: WindowAttachmentNative = create_window_attachment_native(window)

    def allow_offscreen(self) -> bool:
        return allow_window_offscreen(self._window)

    def move_to(self, position: QPoint) -> None:
        move_window_to(self._window, position)

    def set_input_transparent(self, enabled: bool) -> bool:
        return set_window_ignores_mouse_events(self._window, enabled)

    def set_always_on_top(self, enabled: bool) -> bool:
        applied = set_window_always_on_top(self._window, enabled)
        self.window_attachment.set_always_on_top(enabled)
        return applied

    def has_fullscreen_external_window(self) -> bool:
        try:
            return any(window.fullscreen for window in self.window_query.list_windows())
        except Exception:
            return False

    @staticmethod
    def set_auxiliary_always_on_top(window: QWidget, enabled: bool) -> bool:
        return set_window_always_on_top(window, enabled)

    @staticmethod
    def set_show_on_all_spaces(enabled: bool, *windows: QWidget) -> None:
        for window in windows:
            set_window_show_on_all_spaces(window, enabled)
