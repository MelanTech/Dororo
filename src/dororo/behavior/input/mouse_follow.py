"""Godot-equivalent smoothed mouse-follow behavior."""

from __future__ import annotations

from math import pow

from dororo.behavior.constants import InputConstants
from dororo.render.model_controller import ModelController
from dororo.runtime.pet_state import PetState


class MouseFollowBehavior:
    """Map global cursor position to a smoothed Cubism drag target."""

    def __init__(
        self,
        state: PetState,
        model: ModelController,
        smooth_factor: float = InputConstants.MOUSE_FOLLOW_SMOOTH_FACTOR,
    ) -> None:
        self.enabled = True
        self._state = state
        self._model = model
        self.smooth_factor = smooth_factor
        self.model_drag_enabled = True

    def update_pointer(
        self,
        local_x: float,
        local_y: float,
        logical_width: int,
        logical_height: int,
        pixel_ratio: float,
        docked: bool = False,
        delta_seconds: float = 1.0 / 60.0,
    ) -> None:
        """Map the pointer to a frame-rate-independent smoothed gaze target."""
        if logical_width <= 0 or logical_height <= 0:
            return

        half_width = logical_width / 2.0
        half_height = logical_height / 2.0
        target_x = max(-1.0, min(1.0, (local_x - half_width) / half_width))
        target_y = max(-1.0, min(1.0, -(local_y - half_height) / half_height))
        if not self.enabled or docked:
            target_x = 0.0
            target_y = 0.0
        elif self._model.is_horizontal_flipped:
            target_x = -target_x

        reference_frames = max(0.0, min(delta_seconds, 0.1)) * 60.0
        smoothing = 1.0 - pow(1.0 - self.smooth_factor, reference_frames)
        self._state.gaze_x += (target_x - self._state.gaze_x) * smoothing
        self._state.gaze_y += (target_y - self._state.gaze_y) * smoothing

        drag_x = (self._state.gaze_x + 1.0) * half_width * pixel_ratio
        drag_y = (1.0 - self._state.gaze_y) * half_height * pixel_ratio
        if self.model_drag_enabled:
            self._model.set_drag_target(drag_x, drag_y)

    def update(self) -> None:
        """Satisfy the common behavior protocol; input is supplied by the canvas."""
    def set_model(self, model: ModelController) -> None:
        self._model = model
