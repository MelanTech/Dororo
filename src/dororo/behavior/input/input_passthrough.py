"""Transparent-background input pass-through behavior."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint

from dororo.render.alpha_sampler import AlphaMap
from dororo.runtime.pet_state import PetState


class InputPassthroughBehavior:
    """Switch native mouse acceptance using the model alpha cache."""

    def __init__(self, state: PetState, set_native_transparency: Callable[[bool], bool]) -> None:
        self.enabled = True
        self.full_passthrough_enabled = False
        self._state = state
        self._set_native_transparency = set_native_transparency
        self._alpha_map: AlphaMap | None = None
        self._ui_hit_test: Callable[[QPoint], bool] = lambda position: position is None

    def set_alpha_map(self, alpha_map: AlphaMap | None) -> None:
        """Replace the latest model alpha cache produced by the renderer."""
        self._alpha_map = alpha_map

    def set_ui_hit_test(self, hit_test: Callable[[QPoint], bool]) -> None:
        """Register visible Qt controls that must receive input outside model alpha."""
        self._ui_hit_test = hit_test

    def is_model_opaque(self, local_position: QPoint) -> bool:
        """Return whether the rendered model occupies a local canvas position."""
        return self._alpha_map is not None and self._alpha_map.is_opaque(
            local_position.x(), local_position.y()
        )

    def allows_model_hit_test(self, local_position: QPoint) -> bool:
        """Reject known transparent pixels, leaving unknown pixels to the mesh hit test."""
        return self._alpha_map is None or self.is_model_opaque(local_position)

    def update_pointer(self, local_position: QPoint) -> None:
        """Pass through input when the pointer is not over an opaque model pixel."""
        if self.full_passthrough_enabled:
            self._apply(True)
            return
        if not self.enabled or self._alpha_map is None:
            self._apply(False)
            return
        if self._ui_hit_test(local_position):
            self._apply(False)
            return
        model_opaque = self.is_model_opaque(local_position)
        self._apply(not model_opaque)

    def _apply(self, transparent: bool) -> None:
        if transparent == self._state.input_is_transparent:
            return
        if self._set_native_transparency(transparent):
            self._state.input_is_transparent = transparent

    def force(self, transparent: bool) -> None:
        """Synchronize a user-initiated native transparency change with local state."""
        if self.full_passthrough_enabled and not transparent:
            return
        if self._set_native_transparency(transparent):
            self._state.input_is_transparent = transparent

    def set_full_passthrough(self, enabled: bool) -> None:
        """Make the whole pet window accept no mouse input when requested."""
        self.full_passthrough_enabled = enabled
        self.force(enabled)

    def update(self) -> None:
        """Satisfy the common behavior protocol."""
