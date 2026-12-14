"""Visual presentation for a pet window docked to a screen edge."""

from __future__ import annotations

from dataclasses import dataclass

from dororo.behavior.constants import DockConstants
from dororo.behavior.dock.state import DockEdge, DockState
from dororo.render.model_controller import ModelController


@dataclass(frozen=True)
class DockTransform:
    """Target model transform and body visibility for one dock state."""

    offset_x: float
    offset_y: float
    rotation: float
    body_opacity: float


class DockPresentationBehavior:
    """Rotate, half-hide, and reveal the model based on screen-edge docking state."""

    def __init__(
        self,
        model: ModelController,
        state: DockState,
        base_offset_y: float,
    ) -> None:
        self.enabled = True
        self._model = model
        self._state = state
        self._base_offset_y = base_offset_y
        self._offset_x = 0.0
        self._offset_y = base_offset_y
        self._rotation = 0.0
        self._pop_active = False

    @property
    def is_popped(self) -> bool:
        """Whether the dock presentation is currently held in its reveal pose."""
        return self._pop_active

    def set_model(self, model: ModelController) -> None:
        self._model = model

    def update(
        self,
        is_dragging: bool,
        model_hovered: bool,
    ) -> None:
        """Apply a smoothed dock pose and pop the model inward while hovered."""
        edge = self._state.edge if self.enabled else DockEdge.NONE
        if edge is DockEdge.NONE or is_dragging:
            self._pop_active = False
        else:
            # Retract as soon as the cursor leaves the model instead of latching
            # to the whole window rect, so transparent areas retract and pass
            # input through again.
            self._pop_active = model_hovered

        hovered = self._pop_active
        target = self._target_transform(edge, hovered)

        self._offset_x = self._smooth(self._offset_x, target.offset_x)
        self._offset_y = self._smooth(self._offset_y, target.offset_y)
        self._rotation = self._smooth(self._rotation, target.rotation)

        self._model.set_offset(self._offset_x, self._offset_y)
        self._model.set_rotation(self._rotation)
        self._model.set_part_opacity(DockConstants.BODY_PART_ID, target.body_opacity)

    def _target_transform(self, edge: DockEdge, hovered: bool) -> DockTransform:
        if edge is DockEdge.NONE:
            return DockTransform(0.0, self._base_offset_y, 0.0, 1.0)

        amount = DockConstants.HIDDEN_OFFSETS[edge.value]
        if hovered:
            amount *= DockConstants.POP_RATIOS[edge.value]

        if edge is DockEdge.LEFT:
            return DockTransform(
                -amount,
                self._base_offset_y,
                DockConstants.ROTATION_DEGREES[edge.value],
                0.0,
            )
        if edge is DockEdge.RIGHT:
            return DockTransform(
                amount,
                self._base_offset_y,
                DockConstants.ROTATION_DEGREES[edge.value],
                0.0,
            )
        if edge is DockEdge.TOP:
            return DockTransform(
                0.0,
                self._base_offset_y + amount,
                DockConstants.ROTATION_DEGREES[edge.value],
                0.0,
            )
        return DockTransform(
            0.0,
            self._base_offset_y - amount,
            DockConstants.ROTATION_DEGREES[edge.value],
            0.0,
        )

    @staticmethod
    def _smooth(current: float, target: float) -> float:
        return current + (target - current) * DockConstants.PRESENTATION_SMOOTH_FACTOR

    def update_idle(self) -> None:
        """Satisfy the common behavior protocol."""
