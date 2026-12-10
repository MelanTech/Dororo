"""Window dragging behavior independent of the Qt canvas."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint


class WindowDragBehavior:
    """Track a left-button drag and delegate physical window movement."""

    def __init__(
        self,
        get_window_position: Callable[[], QPoint],
        move_window: Callable[[QPoint], None],
        resolve_position: Callable[[QPoint], QPoint] | None = None,
    ) -> None:
        self.enabled = True
        self._get_window_position = get_window_position
        self._move_window = move_window
        self._resolve_position = resolve_position or (lambda position: position)
        self._mouse_origin: QPoint | None = None
        self._window_origin: QPoint | None = None

    @property
    def is_dragging(self) -> bool:
        """Whether a left-button window drag is active."""
        return self._mouse_origin is not None

    def begin(self, global_position: QPoint) -> None:
        """Start a drag from the current window position."""
        if not self.enabled:
            return
        self._mouse_origin = global_position
        self._window_origin = self._get_window_position()

    def move(self, global_position: QPoint) -> None:
        """Move the window by the cursor delta from drag start."""
        if self._mouse_origin is None or self._window_origin is None:
            return
        candidate_position = self._window_origin + global_position - self._mouse_origin
        self._move_window(self._resolve_position(candidate_position))

    def end(self) -> None:
        """End the current drag."""
        self._mouse_origin = None
        self._window_origin = None

    def update(self) -> None:
        """Satisfy the common behavior protocol."""
