"""Wheel-driven window scaling behavior."""

from __future__ import annotations

from collections.abc import Callable


class WindowScaleBehavior:
    """Translate mouse-wheel steps into an application window-scale request."""

    def __init__(self, resize_window: Callable[[float], None]) -> None:
        self.enabled = True
        self._resize_window = resize_window

    def apply_steps(self, steps: float) -> None:
        """Request a proportional window resize."""
        if self.enabled and steps:
            self._resize_window(steps)

    def update(self) -> None:
        """Satisfy the common behavior protocol."""
