"""Tests for unified animation conversion, loading, sampling, and mixing."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dororo.animation.converters import (
    convert_expression3,
    convert_godot_export,
    convert_model_animations,
)
from dororo.animation.loader import AnimationFormatError, load_clip, load_pack, parse_clip
from dororo.animation.runtime import AnimationRuntime
from dororo.animation.sampler import sample_track
from dororo.animation.types import (
    AnimationGraph,
    AnimationPack,
    GraphLayer,
    GraphLayerType,
    GraphState,
    ParameterMetadata,
)
from dororo.behavior.input.mouse_follow import MouseFollowBehavior
from dororo.render.animation_controller import AnimationController
from dororo.render.model_controller import ModelController
from dororo.render.model_paths import animation_directory_for_model
from dororo.runtime.pet_state import PetState

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = next(
    iter(sorted((PROJECT_ROOT / "resources" / "models").rglob("Doro.model3.json"))),
    PROJECT_ROOT / "resources" / "models" / "Doro" / "Doro.model3.json",
)
MANIFEST_PATH = animation_directory_for_model(MODEL_PATH) / "manifest.doroanimpack.json"


def _clip_document(
    *,
    keys: list[dict[str, object]],
    blend: str = "override",
    duration: float = 1.0,
    hold_end: bool = True,
) -> dict[str, object]:
    return {
        "format": "dororo.animation",
        "version": "1.0",
        "id": "test.clip",
        "duration": duration,
        "playback": {"mode": "once", "hold_end": hold_end},
        "fade": {"in": 0.0, "out": 0.0},
        "tracks": [
            {
                "target": {"type": "parameter", "id": "ParamX"},
                "phase": "pre_physics",
                "blend": blend,
                "keys": keys,
            }
        ],
        "events": [],
    }


class AnimationSamplingTests(unittest.TestCase):
    def test_linear_hold_and_jump_interpolation(self) -> None:
        cases = {
            "linear": 5.0,
            "hold": 0.0,
            "jump": 10.0,
        }
        for interpolation, expected in cases.items():
            with self.subTest(interpolation=interpolation):
                clip = parse_clip(
                    _clip_document(
                        keys=[
                            {
                                "time": 0.0,
                                "value": 0.0,
                                "interpolation": {"type": interpolation},
                            },
                            {"time": 1.0, "value": 10.0},
                        ]
                    )
                )
                self.assertAlmostEqual(sample_track(clip.tracks[0], 0.5), expected)

    def test_cubic_bezier_uses_time_and_value_control_points(self) -> None:
        clip = parse_clip(
            _clip_document(
                keys=[
                    {
                        "time": 0.0,
                        "value": 0.0,
                        "interpolation": {
                            "type": "cubic_bezier",
                            "control1": [0.25, 0.0],
                            "control2": [0.75, 1.0],
                        },
                    },
                    {"time": 1.0, "value": 1.0},
                ]
            )
        )
        self.assertAlmostEqual(sample_track(clip.tracks[0], 0.5), 0.5, places=5)

    def test_loader_rejects_out_of_range_keyframe(self) -> None:
        document = _clip_document(keys=[{"time": 2.0, "value": 1.0}])
        with self.assertRaises(AnimationFormatError):
            parse_clip(document)


class AnimationRuntimeTests(unittest.TestCase):
    def test_override_add_and_multiply_layers_are_deterministic(self) -> None:
        override = parse_clip(_clip_document(keys=[{"time": 0.0, "value": 4.0}], blend="override"))
        additive_document = _clip_document(keys=[{"time": 0.0, "value": 2.0}], blend="add")
        additive_document["id"] = "test.add"
        additive = parse_clip(additive_document)
        multiply_document = _clip_document(keys=[{"time": 0.0, "value": 3.0}], blend="multiply")
        multiply_document["id"] = "test.multiply"
        multiply = parse_clip(multiply_document)
        runtime = AnimationRuntime(
            AnimationPack(
                clips={
                    override.id: override,
                    additive.id: additive,
                    multiply.id: multiply,
                }
            ),
            {"ParamX": ParameterMetadata(-100.0, 100.0, 1.0)},
        )
        runtime.play_clip(override.id, layer="base", priority=0)
        runtime.play_clip(additive.id, layer="add", priority=10)
        runtime.play_clip(multiply.id, layer="multiply", priority=20)

        frame = runtime.advance(0.1)

        self.assertEqual(frame.pre_parameters["ParamX"], 18.0)

    def test_parameter_values_are_clamped_to_model_limits(self) -> None:
        clip = parse_clip(_clip_document(keys=[{"time": 0.0, "value": 20.0}]))
        runtime = AnimationRuntime(
            AnimationPack(clips={clip.id: clip}),
            {"ParamX": ParameterMetadata(-1.0, 1.0, 0.0)},
        )
        runtime.play_clip(clip.id, layer="base")
        self.assertEqual(runtime.advance(0.1).pre_parameters["ParamX"], 1.0)

    def test_finished_clip_restores_its_parameter_default(self) -> None:
        document = _clip_document(
            keys=[{"time": 0.0, "value": 1.0}],
            duration=0.2,
            hold_end=False,
        )
        clip = parse_clip(document)
        runtime = AnimationRuntime(
            AnimationPack(clips={clip.id: clip}),
            {"ParamX": ParameterMetadata(-1.0, 1.0, 0.0)},
        )
        runtime.play_clip(clip.id, layer="one_shot")
        self.assertEqual(runtime.advance(0.1).pre_parameters["ParamX"], 1.0)
        self.assertEqual(runtime.advance(0.2).pre_parameters["ParamX"], 0.0)

    def test_crossfade_uses_wall_time_independently_of_clip_speed(self) -> None:
        idle_document = _clip_document(keys=[{"time": 0.0, "value": 10.0}])
        idle_document["id"] = "motion.idle"
        run_document = _clip_document(keys=[{"time": 0.0, "value": 20.0}])
        run_document["id"] = "motion.run"
        idle = parse_clip(idle_document)
        run = parse_clip(run_document)
        graph = AnimationGraph(
            id="test.graph",
            layers=(
                GraphLayer(
                    id="locomotion",
                    type=GraphLayerType.STATE_MACHINE,
                    priority=0,
                    transition=0.2,
                    initial="idle",
                    states={
                        "idle": GraphState("motion.idle"),
                        "run": GraphState("motion.run"),
                    },
                ),
            ),
        )
        runtime = AnimationRuntime(
            AnimationPack(clips={idle.id: idle, run.id: run}, graph=graph),
            {"ParamX": ParameterMetadata(-100.0, 100.0, 0.0)},
        )
        runtime.advance(0.2)
        runtime.request_state("locomotion", "run")
        runtime.set_layer_speed("locomotion", 0.5)

        halfway = runtime.advance(0.1)

        self.assertAlmostEqual(halfway.pre_parameters["ParamX"], 15.0)

    def test_head_blend_space_is_linear_and_neutral_at_center(self) -> None:
        pack = load_pack(MANIFEST_PATH)
        metadata = {
            parameter_id: ParameterMetadata(-100.0, 100.0, 0.0)
            for parameter_id in {
                "AnimLine",
                "AnimLoading1",
                "AnimLoading2",
                "ParamAngleX",
                "ParamAngleY",
                "ParamAngleZ",
                "ParamBreath",
                "ParamExp1",
                "ParamExp4",
            }
        }
        runtime = AnimationRuntime(pack, metadata)
        runtime.advance(0.2)
        runtime.set_blend_position("head", 0.0, 0.0)
        center = runtime.advance(0.0).pre_parameters["ParamAngleX"]
        runtime.set_blend_position("head", 0.5, 0.0)
        halfway = runtime.advance(0.0).pre_parameters["ParamAngleX"]
        runtime.set_blend_position("head", 1.0, 0.0)
        edge = runtime.advance(0.0).pre_parameters["ParamAngleX"]

        self.assertAlmostEqual(halfway, center * 0.6 + 12.0)
        self.assertAlmostEqual(edge, center * 0.2 + 24.0)

    def test_high_speed_mouth_is_an_independent_fading_layer(self) -> None:
        pack = load_pack(MANIFEST_PATH)
        runtime = AnimationRuntime(
            pack,
            {"ParamMouthOpenY": ParameterMetadata(0.0, 1.0, 0.0)},
        )
        runtime.advance(0.2)
        runtime.request_state("movement_mouth", "open")

        opening = runtime.advance(0.075)
        opened = runtime.advance(0.075)
        runtime.request_state("movement_mouth", "closed")
        closing = runtime.advance(0.075)

        self.assertAlmostEqual(opening.pre_parameters["ParamMouthOpenY"], 0.4)
        self.assertAlmostEqual(opened.pre_parameters["ParamMouthOpenY"], 0.8)
        self.assertAlmostEqual(closing.pre_parameters["ParamMouthOpenY"], 0.4)

    def test_chew_opens_the_mouth_then_releases_it(self) -> None:
        pack = load_pack(MANIFEST_PATH)
        runtime = AnimationRuntime(
            pack,
            {"ParamMouthOpenY": ParameterMetadata(0.0, 1.0, 0.0)},
        )
        mouth = "ParamMouthOpenY"
        idle = runtime.advance(0.0).pre_parameters.get(mouth, 0.0)

        self.assertTrue(runtime.trigger("chew"))
        self.assertGreater(runtime.advance(0.15).pre_parameters[mouth], idle)
        finished = runtime.advance(pack.clips["control.chew"].duration)
        self.assertAlmostEqual(finished.pre_parameters.get(mouth, 0.0), idle)


class AnimationControllerTests(unittest.TestCase):
    def test_mouth_opens_only_above_high_movement_speed(self) -> None:
        class RuntimeStub:
            def __init__(self) -> None:
                self.requests: list[tuple[str, str]] = []

            def request_state(self, layer: str, state: str) -> bool:
                self.requests.append((layer, state))
                return True

            def set_layer_speed(self, _layer: str, _speed: float) -> bool:
                return True

        runtime = RuntimeStub()
        controller = AnimationController(
            ModelController(None),
            movement_effect_picker=lambda _effects: "mouth",
        )
        controller._runtime = runtime  # type: ignore[assignment]

        controller.set_locomotion_running(True, 1.0)
        controller.set_locomotion_running(True, 1.3)
        controller.set_locomotion_running(True, 1.0)

        self.assertEqual(
            runtime.requests,
            [
                ("locomotion", "run"),
                ("movement_mouth", "open"),
                ("movement_mouth", "closed"),
            ],
        )

    def test_fast_movement_can_select_star_eyes_without_opening_mouth(self) -> None:
        class RuntimeStub:
            def __init__(self) -> None:
                self.requests: list[tuple[str, str]] = []

            def request_state(self, layer: str, state: str) -> bool:
                self.requests.append((layer, state))
                return True

            def set_layer_speed(self, _layer: str, _speed: float) -> bool:
                return True

        runtime = RuntimeStub()
        controller = AnimationController(
            ModelController(None),
            movement_effect_picker=lambda _effects: "stars",
        )
        controller._runtime = runtime  # type: ignore[assignment]

        controller.set_locomotion_running(True, 1.3)
        controller.set_locomotion_running(False)

        self.assertEqual(
            runtime.requests,
            [
                ("locomotion", "run"),
                ("movement_eyes", "stars"),
                ("locomotion", "idle"),
                ("movement_eyes", "normal"),
            ],
        )


class AnimationConversionTests(unittest.TestCase):
    def test_animation_pack_is_separate_from_model_directory(self) -> None:
        self.assertEqual(
            MANIFEST_PATH,
            PROJECT_ROOT / "resources" / "animations" / "Doro" / "manifest.doroanimpack.json",
        )
        self.assertFalse((MODEL_PATH.parent / "animations").exists())

    def test_expression_blend_mode_is_preserved(self) -> None:
        document = convert_expression3(
            {
                "Type": "Live2D Expression",
                "Parameters": [{"Id": "ParamX", "Value": 0.5, "Blend": "Multiply"}],
            },
            "expression.test",
        )
        clip = parse_clip(document)
        self.assertEqual(clip.tracks[0].blend.value, "multiply")
        self.assertTrue(clip.hold_end)

    def test_checked_in_animation_pack_loads(self) -> None:
        pack = load_pack(MANIFEST_PATH)
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        pack_directory = MANIFEST_PATH.parent
        clip_paths = [
            path.relative_to(pack_directory).as_posix()
            for path in (pack_directory / "clips").rglob("*.doroanim.json")
        ]
        self.assertCountEqual(manifest["clips"].values(), clip_paths)
        self.assertEqual(manifest["clips"]["control.chew"], "clips/control/chew.doroanim.json")
        self.assertIn("motion.idle", pack.clips)
        self.assertIn("motion.run", pack.clips)
        self.assertIn("expression.doubt", pack.clips)
        self.assertIn("control.eye_blink", pack.clips)
        self.assertIn("control.movement_mouth_open", pack.clips)
        self.assertNotIn("godot.expression.doubt", pack.clips)
        self.assertFalse((MANIFEST_PATH.parent / "clips" / "godot").exists())
        self.assertEqual(pack.clips["expression.doubt"].metadata["source"], "godot-animation")
        self.assertNotIn(
            "ParamMouthOpenY",
            {track.target.id for track in pack.clips["motion.run"].tracks},
        )
        self.assertIsNotNone(pack.graph)
        layers = {layer.id: layer for layer in pack.graph.layers}
        self.assertIn("glance", layers)
        self.assertIn("movement_eyes", layers)
        self.assertIn("chew", layers)
        self.assertEqual(layers["chew"].type, GraphLayerType.ONE_SHOT)
        self.assertEqual(layers["chew"].clip, "control.chew")

    def test_model_conversion_is_reproducible(self) -> None:
        if not MODEL_PATH.is_file():
            self.skipTest("Requires the local Doro model export")
        with tempfile.TemporaryDirectory() as first_directory:
            with tempfile.TemporaryDirectory() as second_directory:
                first_root = Path(first_directory)
                second_root = Path(second_directory)
                first_manifest = convert_model_animations(MODEL_PATH, first_root)
                second_manifest = convert_model_animations(MODEL_PATH, second_root)
                first = json.loads(first_manifest.read_text(encoding="utf-8"))
                second = json.loads(second_manifest.read_text(encoding="utf-8"))
                self.assertEqual(first, second)
                for clip_id, relative_path in first["clips"].items():
                    self.assertEqual(relative_path, second["clips"][clip_id])
                    self.assertEqual(
                        json.loads((first_root / relative_path).read_text(encoding="utf-8")),
                        json.loads((second_root / relative_path).read_text(encoding="utf-8")),
                    )

    def test_godot_bezier_handles_are_converted_to_absolute_controls(self) -> None:
        document = {
            "format": "dororo.godot-animation-export",
            "version": "1.0",
            "animations": [
                {
                    "source": "res://anim/motion/test.res",
                    "name": "test",
                    "duration": 1.0,
                    "loop_mode": 2,
                    "tracks": [
                        {
                            "type": 6,
                            "path": ".:ParamX",
                            "interpolation": 1,
                            "enabled": True,
                            "keys": [
                                {
                                    "time": 0.0,
                                    "value": 0.0,
                                    "transition": 1.0,
                                    "in_handle": [-0.1, 0.0],
                                    "out_handle": [0.2, 0.3],
                                },
                                {
                                    "time": 1.0,
                                    "value": 1.0,
                                    "transition": 1.0,
                                    "in_handle": [-0.2, -0.3],
                                    "out_handle": [0.1, 0.0],
                                },
                            ],
                        }
                    ],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory)
            clips = convert_godot_export(document, output)
            clip = load_clip(output / clips["motion.test"])

        interpolation = clip.tracks[0].keys[0].interpolation
        self.assertEqual(clip.playback.value, "ping_pong")
        self.assertEqual(interpolation.control1, (0.2, 0.3))
        self.assertEqual(interpolation.control2, (0.8, 0.7))


class MouseFollowTests(unittest.TestCase):
    def test_smoothing_is_consistent_across_frame_rates(self) -> None:
        class ModelStub:
            is_horizontal_flipped = False

            def set_drag_target(self, _x: float, _y: float) -> None:
                pass

        def gaze_after_one_second(fps: int) -> float:
            state = PetState()
            behavior = MouseFollowBehavior(state, ModelStub())  # type: ignore[arg-type]
            for _ in range(fps):
                behavior.update_pointer(
                    400.0,
                    200.0,
                    400,
                    400,
                    1.0,
                    delta_seconds=1.0 / fps,
                )
            return state.gaze_x

        self.assertAlmostEqual(gaze_after_one_second(60), gaze_after_one_second(120))

    def test_horizontal_gaze_is_inverted_for_a_flipped_model(self) -> None:
        class ModelStub:
            is_horizontal_flipped = True

            def set_drag_target(self, _x: float, _y: float) -> None:
                pass

        state = PetState()
        behavior = MouseFollowBehavior(state, ModelStub())  # type: ignore[arg-type]
        behavior.update_pointer(400.0, 200.0, 400, 400, 1.0)

        self.assertLess(state.gaze_x, 0.0)


if __name__ == "__main__":
    unittest.main()
