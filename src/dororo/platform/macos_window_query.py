"""macOS external-window queries backed by CoreGraphics."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import Quartz
from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from dororo.behavior.constants import WindowAttachmentConstants
from dororo.platform.window_query import ExternalWindow, WindowBounds


@dataclass(frozen=True)
class _CoordinateTransform:
    """Map CoreGraphics screen coordinates to Qt logical global coordinates."""

    scale_x: float = 1.0
    scale_y: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0

    def bounds(self, raw: WindowBounds) -> WindowBounds:
        return WindowBounds(
            round(raw.x * self.scale_x + self.offset_x),
            round(raw.y * self.scale_y + self.offset_y),
            round(raw.width * self.scale_x),
            round(raw.height * self.scale_y),
        )

    def has_similar_scale(self, other: "_CoordinateTransform") -> bool:
        """Ignore transient cross-screen offsets while the coordinate scale is stable."""
        tolerance = 0.001
        return (
            abs(self.scale_x - other.scale_x) <= tolerance
            and abs(self.scale_y - other.scale_y) <= tolerance
        )


class MacOSWindowQueryService:
    """Enumerate eligible on-screen macOS application windows efficiently."""

    def __init__(self, window: QWidget) -> None:
        self._window = window
        self._current_process_id = os.getpid()
        self._cached_transform = _CoordinateTransform()
        self._has_cached_transform = False

    def list_windows(self) -> list[ExternalWindow]:
        """Return eligible visible windows in native front-to-back order."""
        raw_windows = self._visible_raw_windows()
        transform = self._coordinate_transform(raw_windows)
        windows: list[ExternalWindow] = []
        for raw in raw_windows:
            window = self._build_window(raw, transform, len(windows))
            if window is not None:
                windows.append(window)
        return windows

    def get_window(self, window_id: int) -> ExternalWindow | None:
        """Return one visible window without enumerating every desktop window."""
        raw = self._raw_window_info(window_id)
        if raw is None:
            return None
        return self._build_window(raw, self._current_coordinate_transform(), 0)

    def window_exists(self, window_id: int) -> bool:
        """Check all native windows to distinguish a closed target from another Space."""
        windows = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionAll,
            Quartz.kCGNullWindowID,
        )
        return any(int(info.get(Quartz.kCGWindowNumber, 0)) == window_id for info in windows)

    def _visible_raw_windows(self) -> list[dict[str, Any]]:
        options = (
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        )
        return list(Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID))

    def _coordinate_transform(self, raw_windows: list[dict[str, Any]]) -> _CoordinateTransform:
        own_window_id = self._own_window_number()
        if own_window_id is None:
            return self._cached_transform

        own_raw = next(
            (
                raw
                for raw in raw_windows
                if int(raw.get(Quartz.kCGWindowNumber, 0)) == own_window_id
            ),
            None,
        )
        if own_raw is None:
            return self._cached_transform
        return self._coordinate_transform_from_own_raw(own_raw)

    def _current_coordinate_transform(self) -> _CoordinateTransform:
        own_window_id = self._own_window_number()
        if own_window_id is None:
            return self._cached_transform
        own_raw = self._raw_window_info(own_window_id)
        if own_raw is None:
            return self._cached_transform
        return self._coordinate_transform_from_own_raw(own_raw)

    def _coordinate_transform_from_own_raw(
        self,
        own_raw: dict[str, Any],
    ) -> _CoordinateTransform:
        raw_bounds = self._raw_bounds(own_raw)
        geometry = self._window.geometry()
        if raw_bounds.width <= 0 or raw_bounds.height <= 0 or geometry.isEmpty():
            return self._cached_transform

        transform = _CoordinateTransform(
            geometry.width() / raw_bounds.width,
            geometry.height() / raw_bounds.height,
            geometry.x() - raw_bounds.x * geometry.width() / raw_bounds.width,
            geometry.y() - raw_bounds.y * geometry.height() / raw_bounds.height,
        )
        if self._has_cached_transform and self._cached_transform.has_similar_scale(transform):
            return self._cached_transform
        self._cached_transform = transform
        self._has_cached_transform = True
        return transform

    @staticmethod
    def _raw_window_info(window_id: int) -> dict[str, Any] | None:
        windows = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionIncludingWindow,
            window_id,
        )
        return next(
            (
                window
                for window in windows
                if int(window.get(Quartz.kCGWindowNumber, 0)) == window_id
            ),
            None,
        )

    def _build_window(
        self,
        raw: dict[str, Any],
        transform: _CoordinateTransform,
        top_index: int,
    ) -> ExternalWindow | None:
        if int(raw.get(Quartz.kCGWindowLayer, -1)) != 0:
            return None
        if not bool(raw.get(Quartz.kCGWindowIsOnscreen, False)):
            return None

        process_id = int(raw.get(Quartz.kCGWindowOwnerPID, 0))
        if process_id == 0 or process_id == self._current_process_id:
            return None
        if (
            float(raw.get(Quartz.kCGWindowAlpha, 0.0))
            <= WindowAttachmentConstants.VISIBLE_ALPHA_THRESHOLD
        ):
            return None

        bounds = transform.bounds(self._raw_bounds(raw))
        if (
            bounds.width < WindowAttachmentConstants.MINIMUM_TARGET_SIZE
            or bounds.height < WindowAttachmentConstants.MINIMUM_TARGET_SIZE
            or not self._intersects_any_screen(bounds)
        ):
            return None

        screen = self._best_screen(bounds)
        if screen is None:
            return None

        return ExternalWindow(
            window_id=int(raw.get(Quartz.kCGWindowNumber, 0)),
            process_id=process_id,
            title=str(raw.get(Quartz.kCGWindowName, "")),
            owner=str(raw.get(Quartz.kCGWindowOwnerName, "")),
            bounds=bounds,
            minimized=False,
            maximized=self._covers(bounds, screen.availableGeometry()),
            fullscreen=self._covers(bounds, screen.geometry()),
            top_index=top_index,
        )

    def _own_window_number(self) -> int | None:
        try:
            import objc

            view = objc.objc_object(c_void_p=int(self._window.winId()))
            number = int(view.window().windowNumber())
            return number or None
        except Exception:
            return None

    @staticmethod
    def _raw_bounds(raw: dict[str, Any]) -> WindowBounds:
        bounds = raw.get(Quartz.kCGWindowBounds, {})
        return WindowBounds(
            round(float(bounds.get("X", 0))),
            round(float(bounds.get("Y", 0))),
            round(float(bounds.get("Width", 0))),
            round(float(bounds.get("Height", 0))),
        )

    @staticmethod
    def _intersection_area(first: WindowBounds, second: QRect) -> int:
        left = max(first.x, second.left())
        top = max(first.y, second.top())
        right = min(first.right, second.right() + 1)
        bottom = min(first.bottom, second.bottom() + 1)
        return max(0, right - left) * max(0, bottom - top)

    def _intersects_any_screen(self, bounds: WindowBounds) -> bool:
        return any(
            self._intersection_area(bounds, screen.geometry()) > 0
            for screen in QGuiApplication.screens()
        )

    def _best_screen(self, bounds: WindowBounds):
        screens = QGuiApplication.screens()
        if not screens:
            return None
        return max(screens, key=lambda screen: self._intersection_area(bounds, screen.geometry()))

    def _covers(self, bounds: WindowBounds, target: QRect) -> bool:
        return (
            abs(bounds.x - target.x()) <= WindowAttachmentConstants.FULLSCREEN_TOLERANCE
            and abs(bounds.y - target.y()) <= WindowAttachmentConstants.FULLSCREEN_TOLERANCE
            and abs(bounds.width - target.width()) <= WindowAttachmentConstants.FULLSCREEN_TOLERANCE
            and abs(bounds.height - target.height())
            <= WindowAttachmentConstants.FULLSCREEN_TOLERANCE
        )
