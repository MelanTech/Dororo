"""Dock hover expression behavior modeled after the original Godot dock_pop script."""

from __future__ import annotations

import time
from collections.abc import Callable

from dororo.behavior.dock.state import DockState
from dororo.render.animation_controller import AnimationController, ExpressionName
from dororo.render.constants import AnimationConstants


class DockExpressionBehavior:
    """Escalate dock-hover expressions by entry count and reset after inactivity."""

    def __init__(
        self,
        state: DockState,
        animation: AnimationController,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.enabled = True
        self._state = state
        self._animation = animation
        self._clock = clock
        self._hovered = False
        self._entry_count = 0
        self._last_entry_at: float | None = None
        self._was_active = False

    @property
    def entry_count(self) -> int:
        """Number of dock-hover entries in the current escalation window."""
        return self._entry_count

    def set_animation(self, animation: AnimationController) -> None:
        self._animation = animation

    def update(self, is_dragging: bool, model_hovered: bool) -> None:
        """Update idle, doubt, and angry dock expressions from the pointer state."""
        now = self._clock()
        self._reset_expired_entries(now)

        active = self.enabled and self._state.is_docked and not is_dragging
        if not active:
            if self._was_active:
                self._animation.set_expression(ExpressionName.IDLE)
            self._hovered = False
            self._was_active = False
            return

        if model_hovered and not self._hovered:
            self._entry_count += 1
            self._last_entry_at = now

        if model_hovered:
            self._apply_hover_expression()
        else:
            self._animation.set_expression(ExpressionName.IDLE)

        self._hovered = model_hovered
        self._was_active = True

    def reset(self) -> None:
        """Clear accumulated entries when docking is cancelled or manually reset."""
        self._hovered = False
        self._entry_count = 0
        self._last_entry_at = None
        self._was_active = False
        self._animation.set_expression(ExpressionName.IDLE)

    def _apply_hover_expression(self) -> None:
        if self._entry_count >= AnimationConstants.DOCK_ANGRY_ENTRY_COUNT:
            self._animation.set_expression(ExpressionName.DOCK_ANGRY)
        elif self._entry_count >= AnimationConstants.DOCK_DOUBT_ENTRY_COUNT:
            self._animation.set_expression(ExpressionName.DOCK_DOUBT)

    def _reset_expired_entries(self, now: float) -> None:
        if self._last_entry_at is None:
            return
        if now - self._last_entry_at >= AnimationConstants.DOCK_EXPRESSION_RESET_SECONDS:
            self._entry_count = 0
            self._last_entry_at = None
