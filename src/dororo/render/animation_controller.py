"""Semantic animation orchestration for one Live2D model."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from random import choice, uniform

from dororo.animation import AnimationFrame, AnimationRuntime, load_pack
from dororo.animation.loader import AnimationFormatError, validate_clip_targets
from dororo.animation.types import BlendMode, GraphLayerType
from dororo.render.constants import AnimationConstants
from dororo.render.model_controller import ModelController
from dororo.render.model_paths import animation_directory_for_model


class ExpressionName(str, Enum):
    """Expressions understood by Dororo behaviors and higher-level services."""

    IDLE = "idle"
    DOCK_DOUBT = "dock_doubt"
    DOCK_ANGRY = "dock_angry"
    RESTING = "resting"
    PETTING_FACE = "petting_face"
    PETTING_LEG = "petting_leg"


class AnimationController:
    """Map semantic animation requests to the concrete loaded model resources."""

    def __init__(
        self,
        model: ModelController,
        movement_effect_picker: Callable[[tuple[str, ...]], str] = choice,
    ) -> None:
        self._model = model
        self._movement_effect_picker = movement_effect_picker
        self._current_expression: ExpressionName | None = None
        self._petting_expression_active = False
        self._locomotion_running = False
        self._movement_mouth_open = False
        self._movement_star_eyes = False
        self._fast_movement_active = False
        self._runtime: AnimationRuntime | None = None
        self._frame = AnimationFrame()
        self._custom_blink = False
        self._blink_remaining = AnimationConstants.EYE_BLINK_INTERVAL_SECONDS

    @property
    def current_expression(self) -> ExpressionName | None:
        """Return the semantic expression that is currently active."""
        return self._current_expression

    @property
    def controls_head(self) -> bool:
        """Whether the custom graph owns directional head animation."""
        return self._runtime is not None and self._runtime.has_layer(
            "head", GraphLayerType.BLEND_SPACE_2D
        )

    @property
    def controls_glance(self) -> bool:
        """Whether the custom graph provides an independent glance layer."""
        return self._runtime is not None and self._runtime.has_layer(
            "glance", GraphLayerType.BLEND_SPACE_2D
        )

    def initialize(self) -> bool:
        """Apply the default idle expression after the model has loaded."""
        self._current_expression = None
        self._petting_expression_active = False
        model_path = self._model.model_path
        if model_path is not None:
            manifest_path = (
                animation_directory_for_model(model_path)
                / AnimationConstants.ANIMATION_MANIFEST_NAME
            )
            if manifest_path.is_file():
                pack = load_pack(manifest_path)
                errors = [
                    error
                    for clip in pack.clips.values()
                    for error in validate_clip_targets(
                        clip,
                        parameter_ids=set(self._model.parameter_ids()),
                        parameter_groups=set(self._model.parameter_groups()),
                        part_ids=set(self._model.part_ids()),
                    )
                ]
                if errors:
                    raise AnimationFormatError("\n".join(errors))
                controls_breath = any(
                    track.target.id == "ParamBreath"
                    for clip in pack.clips.values()
                    for track in clip.tracks
                )
                self._runtime = AnimationRuntime(
                    pack,
                    self._model.parameter_metadata(),
                    self._model.parameter_groups(),
                )
                self._custom_blink = self._runtime.has_layer("eye_blink", GraphLayerType.ONE_SHOT)
                self._model.prepare_custom_animation(
                    auto_blink=not self._custom_blink,
                    auto_breath=not controls_breath,
                )
                self._locomotion_running = False
                self._movement_mouth_open = False
                self._movement_star_eyes = False
                self._fast_movement_active = False
        return self.set_expression(ExpressionName.IDLE)

    def set_expression(self, expression: ExpressionName, *, force: bool = False) -> bool:
        """Apply one semantic expression, skipping redundant model calls."""
        if self._petting_expression_active:
            return False
        return self._apply_expression(expression, force=force)

    def set_petting_expression(self, expression: ExpressionName) -> None:
        """Keep a petting expression in control until the gesture ends."""
        if self._petting_expression_active and expression is self._current_expression:
            return
        if not self._apply_expression(expression, force=True, blend=BlendMode.OVERRIDE):
            return
        self._petting_expression_active = True
        if expression is ExpressionName.PETTING_FACE and self._runtime is not None:
            self._runtime.stop_layer("eye_blink")

    def clear_petting_expression(self) -> None:
        """Release the expression override and transition to idle."""
        if self._petting_expression_active:
            self._petting_expression_active = False
            self.set_expression(ExpressionName.IDLE)

    def _apply_expression(
        self,
        expression: ExpressionName,
        *,
        force: bool = False,
        blend: BlendMode | None = None,
    ) -> bool:
        if not force and expression is self._current_expression:
            return True

        if self._runtime is not None:
            state_id = AnimationConstants.EXPRESSION_STATES[expression.value]
            if not self._runtime.request_state(
                AnimationConstants.EXPRESSION_LAYER_ID,
                state_id,
                force=force,
                blend=blend,
            ):
                return False
        else:
            expression_id = AnimationConstants.EXPRESSION_IDS[expression.value]
            if not self._model.set_expression(expression_id):
                return False

        self._current_expression = expression
        return True

    def advance_pre_physics(self, delta_seconds: float) -> list[str]:
        """Advance custom playback and apply values used as Cubism physics inputs."""
        if self._runtime is None:
            return []
        if self._custom_blink and self._current_expression is not ExpressionName.PETTING_FACE:
            self._blink_remaining -= max(0.0, delta_seconds)
            if self._blink_remaining <= 0.0:
                self._runtime.trigger("eye_blink")
                self._blink_remaining = AnimationConstants.EYE_BLINK_INTERVAL_SECONDS + uniform(
                    0.0, AnimationConstants.EYE_BLINK_NOISE_SECONDS
                )
        self._frame = self._runtime.advance(delta_seconds)
        self._model.set_parameters(self._frame.pre_parameters)
        for part_id, opacity in self._frame.pre_parts.items():
            self._model.set_part_opacity(part_id, opacity)
        self._model.apply_model_transforms(self._frame.pre_transforms)
        return [event.name for event in self._frame.events]

    def apply_post_physics(self) -> None:
        """Apply tracks that intentionally override Cubism physics and pose outputs."""
        if self._runtime is None:
            return
        self._model.set_parameters(self._frame.post_parameters)
        for part_id, opacity in self._frame.post_parts.items():
            self._model.set_part_opacity(part_id, opacity)
        self._model.apply_model_transforms(self._frame.post_transforms)

    def set_head_target(self, x: float, y: float) -> bool:
        """Drive the optional two-dimensional head blend space."""
        if self._runtime is None:
            return False
        return self._runtime.set_blend_position("head", x, y)

    def set_glance_target(self, x: float, y: float) -> bool:
        """Drive the independent autonomous-glance blend space."""
        if self._runtime is None:
            return False
        return self._runtime.set_blend_position("glance", x, y)

    def trigger_eye_blink(self) -> bool:
        """Trigger the optional custom eye-blink one-shot."""
        if self._runtime is None:
            return False
        return self._runtime.trigger("eye_blink")

    def play_chew(self) -> None:
        """Play the optional mouth feedback over the regular animation."""
        if self._runtime is not None:
            self._runtime.trigger("chew")

    def stop_chew(self) -> None:
        """Clear mouth feedback when a later feeding attempt fails."""
        if self._runtime is not None:
            self._runtime.stop_layer("chew")

    def set_locomotion_running(self, running: bool, speed: float = 1.0) -> bool:
        """Select the idle or run locomotion state when the graph provides it."""
        if self._runtime is None:
            return False
        running = bool(running)
        if running != self._locomotion_running:
            if not self._runtime.request_state(
                "locomotion",
                "run" if running else "idle",
            ):
                return False
            self._locomotion_running = running
        if running:
            self._runtime.set_layer_speed("locomotion", max(0.5, min(1.8, speed)))
        fast_movement = running and speed >= AnimationConstants.MOUTH_OPEN_SPEED_THRESHOLD
        if fast_movement and not self._fast_movement_active:
            self._set_movement_effect(
                self._movement_effect_picker(AnimationConstants.FAST_MOVEMENT_EFFECTS)
            )
        elif not fast_movement and self._fast_movement_active:
            self._set_movement_effect("none")
        self._fast_movement_active = fast_movement
        return True

    def _set_movement_effect(self, effect: str) -> None:
        if self._runtime is None:
            return
        mouth_open = effect in {"mouth", "both"}
        star_eyes = effect in {"stars", "both"}
        if mouth_open != self._movement_mouth_open:
            if self._runtime.request_state(
                AnimationConstants.MOVEMENT_MOUTH_LAYER_ID,
                "open" if mouth_open else "closed",
            ):
                self._movement_mouth_open = mouth_open
        if star_eyes != self._movement_star_eyes:
            if self._runtime.request_state(
                AnimationConstants.MOVEMENT_EYES_LAYER_ID,
                "stars" if star_eyes else "normal",
            ):
                self._movement_star_eyes = star_eyes

    def play_motion(self, group: str, index: int, priority: int = 3) -> bool:
        """Play a declared Cubism motion for future behavior and Agent actions."""
        return self._model.start_motion(group, index, priority)

    def stop_all_motions(self) -> None:
        """Stop model motions without changing the selected expression."""
        if self._runtime is not None:
            self._runtime.stop_all()
        self._model.stop_all_motions()
