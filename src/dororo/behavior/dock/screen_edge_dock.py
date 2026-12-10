"""Screen-edge window docking behavior modeled after the original Godot project."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QGuiApplication

from dororo.behavior.constants import DockConstants
from dororo.behavior.dock.state import DockEdge, DockState


class ScreenEdgeDockBehavior:
    """Snap a dragged pet window to the nearest usable screen edge."""

    def __init__(self, get_window_size: Callable[[], QSize], state: DockState) -> None:
        self.enabled = True
        self.use_available_geometry = True
        self.state = state
        self._get_window_size = get_window_size

    @property
    def is_docked(self) -> bool:
        """Whether the current state is attached to a screen edge."""
        return self.state.is_docked

    @property
    def docked_edge(self) -> DockEdge:
        """Expose the selected edge for compatibility with existing callers."""
        return self.state.edge

    @docked_edge.setter
    def docked_edge(self, edge: DockEdge) -> None:
        """Update the shared dock selection."""
        self.state.attach_to_screen(edge)

    def snap(self, candidate_position: QPoint) -> QPoint:
        """Return a screen-edge-snapped position when the drag enters the dock threshold."""
        if not self.enabled:
            self.state.reset()
            return candidate_position

        window_size = self._get_window_size()
        screen = self._screen_for(candidate_position, window_size)
        if screen is None:
            self.state.reset()
            return candidate_position

        screen_rect = self._rect_for_screen(screen)
        return self._snap_to_rect(candidate_position, window_size, screen_rect)

    def realign_after_resize(self, position: QPoint, screen_rect: QRect) -> QPoint:
        """Keep an existing screen-edge attachment fixed after a window resize."""
        if not self.state.is_docked or self.state.is_window_attached:
            return position
        return self._position_for_edge(
            self.state.edge,
            position,
            self._get_window_size(),
            screen_rect,
        )

    def current_scope_rect(self, position: QPoint, size: QSize) -> QRect | None:
        """Return the active screen rectangle for the current dock-scope setting."""
        screen = self._screen_for(position, size)
        if screen is None:
            return None
        return self._rect_for_screen(screen)

    def _snap_to_rect(
        self, candidate_position: QPoint, window_size: QSize, screen_rect: QRect
    ) -> QPoint:
        """Resolve the nearest edge in a reusable, testable screen rectangle."""
        center = self._window_center(candidate_position, window_size)
        threshold = max(1, round(window_size.width() * DockConstants.EDGE_THRESHOLD_RATIO))
        distances = {
            DockEdge.LEFT: abs(center.x() - screen_rect.left()),
            DockEdge.RIGHT: abs(screen_rect.right() - center.x()),
            DockEdge.TOP: abs(center.y() - screen_rect.top()),
            DockEdge.BOTTOM: abs(screen_rect.bottom() - center.y()),
        }
        edge, distance = min(distances.items(), key=lambda item: item[1])
        if distance > threshold:
            self.state.reset()
            return candidate_position

        self.state.attach_to_screen(edge)
        return self._position_for_edge(edge, candidate_position, window_size, screen_rect)

    @staticmethod
    def _position_for_edge(
        edge: DockEdge,
        candidate_position: QPoint,
        window_size: QSize,
        screen_rect: QRect,
    ) -> QPoint:
        """Align the window frame to a selected usable-screen edge."""
        if edge is DockEdge.LEFT:
            return QPoint(screen_rect.left(), candidate_position.y())
        if edge is DockEdge.RIGHT:
            return QPoint(screen_rect.right() - window_size.width() + 1, candidate_position.y())
        if edge is DockEdge.TOP:
            return QPoint(candidate_position.x(), screen_rect.top())
        return QPoint(candidate_position.x(), screen_rect.bottom() - window_size.height() + 1)

    @staticmethod
    def _window_center(position: QPoint, size: QSize) -> QPoint:
        """Return a global window center from its top-left position and logical size."""
        return QPoint(position.x() + size.width() // 2, position.y() + size.height() // 2)

    def _screen_for(self, position: QPoint, size: QSize):
        center = self._window_center(position, size)
        return QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()

    def _rect_for_screen(self, screen) -> QRect:
        return screen.availableGeometry() if self.use_available_geometry else screen.geometry()

    def update(self) -> None:
        """Satisfy the common behavior protocol."""
