"""Cross-platform external application window queries for window attachment."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class WindowBounds:
    """A platform-neutral global rectangle using Qt logical coordinates."""

    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


@dataclass(frozen=True)
class ExternalWindow:
    """Visible external application window eligible for attachment."""

    window_id: int
    process_id: int
    title: str
    owner: str
    bounds: WindowBounds
    minimized: bool
    maximized: bool
    fullscreen: bool
    top_index: int

    @property
    def is_attachable(self) -> bool:
        """Return whether this window can be used as an attachment target."""
        return not self.minimized and not self.maximized and not self.fullscreen


class WindowQueryService(Protocol):
    """Read-only platform API used by the window-attachment behavior."""

    def list_windows(self) -> list[ExternalWindow]:
        """Return visible application windows from front to back."""

    def get_window(self, window_id: int) -> ExternalWindow | None:
        """Return one currently visible application window."""

    def window_exists(self, window_id: int) -> bool:
        """Return whether a native window still exists outside the visible list."""


class UnsupportedWindowQueryService:
    """No-op fallback for unsupported platforms or unavailable native APIs."""

    def list_windows(self) -> list[ExternalWindow]:
        return []

    def get_window(self, window_id: int) -> ExternalWindow | None:
        del window_id
        return None

    def window_exists(self, window_id: int) -> bool:
        del window_id
        return False


def create_window_query_service(window) -> WindowQueryService:
    """Create the native query implementation for the active desktop platform."""
    if sys.platform == "darwin":
        from dororo.platform.macos_window_query import MacOSWindowQueryService

        return MacOSWindowQueryService(window)
    if sys.platform == "win32":
        from dororo.platform.windows_window_query import WindowsWindowQueryService

        return WindowsWindowQueryService(window)
    return UnsupportedWindowQueryService()
