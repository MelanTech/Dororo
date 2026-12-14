"""Composition root for the model controller and local pet behaviors."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize

from dororo.behavior.activity import AmbientActivityBehavior
from dororo.behavior.constants import DockConstants, InputConstants
from dororo.behavior.dock.dock_expression import DockExpressionBehavior
from dororo.behavior.dock.dock_presentation import DockPresentationBehavior
from dororo.behavior.dock.screen_edge_dock import ScreenEdgeDockBehavior
from dororo.behavior.dock.state import DockState, DockTarget
from dororo.behavior.dock.window_attachment import WindowAttachmentBehavior
from dororo.behavior.input.input_passthrough import InputPassthroughBehavior
from dororo.behavior.input.mouse_follow import MouseFollowBehavior
from dororo.behavior.window.window_drag import WindowDragBehavior
from dororo.behavior.window.window_scale import WindowScaleBehavior
from dororo.platform.window_attachment_native import WindowAttachmentNative
from dororo.platform.window_query import WindowQueryService
from dororo.render.alpha_sampler import AlphaSampler
from dororo.render.animation_controller import AnimationController, ExpressionName
from dororo.render.model_controller import ModelController
from dororo.runtime.pet_state import PetState


class PetRuntime:
    """Run independent local behaviors against one Live2D model."""

    def __init__(
        self,
        model_path: Path | None,
        get_window_position: Callable[[], QPoint],
        get_window_size: Callable[[], QSize],
        move_window: Callable[[QPoint], None],
        resize_window: Callable[[float], None],
        set_native_input_transparent: Callable[[bool], bool],
        window_query_service: WindowQueryService,
        window_attachment_native: WindowAttachmentNative,
        set_window_hidden: Callable[[bool], None],
        get_available_geometry: Callable[[QPoint, QSize], QRect | None],
    ) -> None:
        self._get_window_position = get_window_position
        self._get_window_size = get_window_size
        self._move_window = move_window
        self.state = PetState()
        self.model = ModelController(model_path)
        self.animation = AnimationController(self.model)
        self._alpha_sampler = AlphaSampler()
        self._frame_count = 0
        self._last_frame_at: float | None = None
        self._petting_held = False
        self._model_vertical_offset = DockConstants.MODEL_BASE_VERTICAL_OFFSET
        self.placement_preview = False
        self.mouse_follow = MouseFollowBehavior(self.state, self.model)
        self.dock_state = DockState()
        self.screen_edge_dock = ScreenEdgeDockBehavior(get_window_size, self.dock_state)
        self.window_attachment = WindowAttachmentBehavior(
            self.dock_state,
            self.screen_edge_dock,
            window_query_service,
            get_window_size,
            move_window,
            set_window_hidden,
            window_attachment_native,
        )
        self.window_drag = WindowDragBehavior(
            get_window_position,
            move_window,
            self.window_attachment.resolve_position,
        )
        self.dock_presentation = DockPresentationBehavior(
            self.model,
            self.dock_state,
            self._model_vertical_offset,
        )
        self.dock_expression = DockExpressionBehavior(self.dock_state, self.animation)
        self.window_scale = WindowScaleBehavior(resize_window)
        self.ambient_activity = AmbientActivityBehavior(
            get_window_position,
            get_window_size,
            move_window,
            get_available_geometry,
        )
        self.random_wander = self.ambient_activity
        self.input_passthrough = InputPassthroughBehavior(self.state, set_native_input_transparent)

    @property
    def is_model_loaded(self) -> bool:
        """Whether the model was loaded successfully."""
        return self.model.is_loaded

    @property
    def is_docked(self) -> bool:
        """Whether the pet is attached to a screen edge or external window."""
        return self.dock_state.is_docked

    @property
    def model_path(self) -> Path | None:
        """Configured model path."""
        return self.model.model_path

    @property
    def is_petting_held(self) -> bool:
        """Whether a right-button gesture started on the pet."""
        return self._petting_held

    def initialize_context(
        self, logical_width: int, logical_height: int, pixel_ratio: float
    ) -> None:
        """Load the model within the current OpenGL context."""
        self.load_skin(self.model_path, logical_width, logical_height, pixel_ratio)

    def load_skin(
        self,
        path: Path | None,
        logical_width: int,
        logical_height: int,
        pixel_ratio: float,
        persist: Callable[[], None] | None = None,
    ) -> None:
        """Stage a model and its animation before publishing either to behaviors."""
        model = ModelController(path)
        animation = AnimationController(model)
        try:
            model.initialize_context(
                round(logical_width * pixel_ratio), round(logical_height * pixel_ratio)
            )
            model.set_offset(0.0, self._model_vertical_offset)
            model.set_horizontal_flip(self.model.is_horizontal_flipped)
            animation.initialize()
            if persist is not None:
                persist()
        except Exception:
            model.release()
            raise
        previous = self.model
        self.model = model
        self.animation = animation
        self.mouse_follow.set_model(model)
        self.dock_presentation.set_model(model)
        self.dock_expression.set_animation(animation)
        previous.release()
        self.mouse_follow.model_drag_enabled = not self.animation.controls_head
        self.input_passthrough.set_alpha_map(None)
        self._last_frame_at = time.monotonic()

    def resize(self, logical_width: int, logical_height: int, pixel_ratio: float) -> None:
        """Propagate a Qt resize to the physical model framebuffer size."""
        self.input_passthrough.set_alpha_map(None)
        self.model.resize(round(logical_width * pixel_ratio), round(logical_height * pixel_ratio))

    def render_frame(
        self,
        local_cursor: QPoint,
        logical_width: int,
        logical_height: int,
        pixel_ratio: float,
        *,
        keep_mouse_input: bool = False,
    ) -> None:
        """Run local behaviors, update the model, draw it, and refresh alpha input data."""
        now = time.monotonic()
        if self._last_frame_at is None:
            delta_seconds = 1.0 / 60.0
        else:
            delta_seconds = min(0.1, max(0.0, now - self._last_frame_at))
        self._last_frame_at = now

        self.model.clear_framebuffer()
        self.window_attachment.update(self.window_drag.is_dragging)
        global_cursor = self._get_window_position() + local_cursor
        position_controlled = self.window_drag.is_dragging or self.placement_preview
        self.ambient_activity.update(
            position_controlled,
            self.is_docked,
            global_cursor if self.mouse_follow.enabled else None,
            delta_seconds,
        )
        self._sync_wander_orientation()
        self.animation.set_locomotion_running(
            self.ambient_activity.is_moving,
            self.ambient_activity.movement_speed_scale,
        )
        if self.ambient_activity.enabled and not self.is_docked and not position_controlled:
            self.animation.set_expression(ExpressionName(self.ambient_activity.expression_name))
        self.mouse_follow.update_pointer(
            local_cursor.x(),
            local_cursor.y(),
            logical_width,
            logical_height,
            pixel_ratio,
            self.screen_edge_dock.is_docked,
            delta_seconds,
        )
        if self.animation.controls_head:
            self.animation.set_head_target(self.state.gaze_x, self.state.gaze_y)
        if self.animation.controls_glance:
            look_x, look_y, look_weight = self.ambient_activity.look_override
            if not self.ambient_activity.enabled:
                look_weight = 0.0
            if self.model.is_horizontal_flipped:
                look_x = -look_x
            self.animation.set_glance_target(
                look_x * look_weight,
                look_y * look_weight,
            )
        model_hovered = self.input_passthrough.is_model_opaque(local_cursor)
        self.dock_presentation.update(
            self.window_drag.is_dragging,
            model_hovered,
        )
        self.dock_expression.update(
            self.window_drag.is_dragging,
            self.dock_presentation.is_popped,
        )
        if self._petting_held:
            self._update_petting(local_cursor, pixel_ratio)
        self.animation.advance_pre_physics(delta_seconds)
        self.model.update()
        self.animation.apply_post_physics()
        self.model.draw()

        self._frame_count += 1
        if self._frame_count % InputConstants.ALPHA_SAMPLE_FRAME_INTERVAL == 0:
            self.input_passthrough.set_alpha_map(
                self._alpha_sampler.capture(logical_width, logical_height, pixel_ratio)
            )
        if not (self.window_drag.is_dragging or keep_mouse_input):
            self.input_passthrough.update_pointer(local_cursor)

    def _sync_wander_orientation(self) -> None:
        if self.is_docked:
            self.model.set_horizontal_flip(False)
            self.ambient_activity.clear_facing_direction()
            return
        facing_right = self.ambient_activity.facing_right
        if facing_right is not None:
            self.model.set_horizontal_flip(facing_right)

    def begin_window_drag(self, global_position: QPoint) -> None:
        """Forward a left-button press to the window-drag behavior."""
        self.window_attachment.begin_drag()
        self.window_drag.begin(global_position)

    def update_window_drag(self, global_position: QPoint) -> None:
        """Forward pointer movement to the window-drag behavior."""
        self.window_drag.move(global_position)

    def end_window_drag(self) -> None:
        """Forward a left-button release to the window-drag behavior."""
        self.window_drag.end()
        self.window_attachment.end_drag()

    def begin_petting(self, local_position: QPoint, pixel_ratio: float) -> bool:
        """Start tracking a right-button hold delivered to the canvas."""
        self._petting_held = (
            self.is_model_loaded
            and not self.full_input_passthrough_enabled
            and self.input_passthrough.allows_model_hit_test(local_position)
        )
        if self._petting_held:
            self._update_petting(local_position, pixel_ratio)
        return self._petting_held

    def end_petting(self) -> None:
        """End the right-button hold and let regular expressions resume."""
        self._petting_held = False
        self.animation.clear_petting_expression()

    def _update_petting(self, local_position: QPoint, pixel_ratio: float) -> None:
        if not self.input_passthrough.allows_model_hit_test(local_position):
            return
        x = local_position.x() * pixel_ratio
        y = local_position.y() * pixel_ratio
        if self.model.is_drawable_hit("Face", x, y):
            self.animation.set_petting_expression(ExpressionName.PETTING_FACE)
        elif self.model.is_drawable_hit("Leg_back_L", x, y):
            self.animation.set_petting_expression(ExpressionName.PETTING_LEG)

    def scale_window(self, steps: float) -> None:
        """Forward wheel steps to the window-scale behavior."""
        self.window_scale.apply_steps(steps)

    def realign_window_attachment(self) -> None:
        """Keep a window-attached pet outside the target after a size change."""
        self.window_attachment.realign_after_resize()

    def realign_screen_edge_dock(self, position: QPoint, screen_rect: QRect) -> QPoint:
        """Return the post-resize position that preserves a screen-edge attachment."""
        return self.screen_edge_dock.realign_after_resize(position, screen_rect)

    def set_input_passthrough_enabled(self, enabled: bool) -> None:
        """Enable or disable transparent-background input pass-through."""
        self.state.input_passthrough_enabled = enabled
        self.input_passthrough.enabled = enabled
        if not enabled:
            self.input_passthrough.force(False)

    def set_mouse_follow_enabled(self, enabled: bool) -> None:
        """Toggle the local mouse-follow behavior."""
        self.mouse_follow.enabled = enabled

    def set_random_wander_enabled(self, enabled: bool) -> None:
        """Toggle idle random movement."""
        self.ambient_activity.set_enabled(enabled)
        if not enabled:
            self.animation.set_expression(ExpressionName.IDLE)

    def set_wander_style(self, style: str) -> None:
        """Choose the autonomous activity intensity profile."""
        self.ambient_activity.set_style(style)

    def set_screen_edge_dock_enabled(self, enabled: bool) -> None:
        """Toggle screen-edge docking and clear an active screen dock when disabled."""
        self.screen_edge_dock.enabled = enabled
        if not enabled and self.dock_state.target is DockTarget.SCREEN:
            self.dock_state.reset()

    def set_window_attachment_enabled(self, enabled: bool) -> None:
        """Toggle external-window attachment and detach when disabled."""
        self.window_attachment.enabled = enabled
        if not enabled:
            self.window_attachment.reset()

    def set_dock_scope(self, scope: str) -> None:
        """Choose whether screen-edge docking uses the work area or full screen."""
        self.screen_edge_dock.use_available_geometry = scope != "screen"
        if self.dock_state.target is not DockTarget.SCREEN:
            return
        position = self._get_window_position()
        size = self._get_window_size()
        scope_rect = self.screen_edge_dock.current_scope_rect(position, size)
        if scope_rect is None:
            return
        self._move_window(self.screen_edge_dock.realign_after_resize(position, scope_rect))

    @property
    def full_input_passthrough_enabled(self) -> bool:
        """Whether the entire pet window currently ignores mouse input."""
        return self.input_passthrough.full_passthrough_enabled

    def set_full_input_passthrough(self, enabled: bool) -> None:
        """Toggle whole-window mouse pass-through independently of alpha hit testing."""
        if enabled:
            self.end_petting()
        self.input_passthrough.set_full_passthrough(enabled)

    def set_ui_hit_test(self, hit_test: Callable[[QPoint], bool]) -> None:
        """Register visible UI regions that must stay interactive over transparent canvas."""
        self.input_passthrough.set_ui_hit_test(hit_test)

    def force_input_transparent(self, transparent: bool) -> None:
        """Synchronize an explicit UI input-transparency action with the behavior state."""
        self.input_passthrough.force(transparent)
