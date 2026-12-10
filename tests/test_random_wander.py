"""Focused tests for idle random movement and complete input pass-through."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, QRect, QSize

from dororo.behavior.activity import ActivityKind
from dororo.behavior.input.input_passthrough import InputPassthroughBehavior
from dororo.behavior.window.random_wander import RandomWanderBehavior
from dororo.render.model_controller import ModelController
from dororo.runtime.pet_state import PetState


class RandomWanderBehaviorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 0.0
        self.position = QPoint(100, 120)
        self.size = QSize(100, 100)
        self.moves: list[QPoint] = []

        def move(position: QPoint) -> None:
            self.position = position
            self.moves.append(position)

        self.behavior = RandomWanderBehavior(
            lambda: self.position,
            lambda: self.size,
            move,
            lambda _position, _size: QRect(0, 0, 500, 400),
            lambda: self.now,
            lambda lower, upper: upper,
            lambda: 1.0,
        )

    def test_observes_first_then_roams_in_short_segments(self) -> None:
        self.behavior.set_enabled(True)
        self.behavior.update(is_dragging=False, is_docked=False)
        self.assertFalse(self.behavior.is_moving)
        self.assertIs(self.behavior.activity, ActivityKind.OBSERVE)

        self.now = 12.0
        self.behavior.update(is_dragging=False, is_docked=False, cursor_position=QPoint(250, 200))
        self.assertTrue(self.behavior.is_moving)
        self.assertIs(self.behavior.activity, ActivityKind.ROAM)

        self.now += 0.1
        self.behavior.update(
            is_dragging=False,
            is_docked=False,
            cursor_position=QPoint(250, 200),
            delta_seconds=0.1,
        )
        self.now += 0.15
        self.behavior.update(
            is_dragging=False,
            is_docked=False,
            cursor_position=QPoint(250, 200),
            delta_seconds=0.1,
        )
        self.assertTrue(self.behavior.facing_right)
        self.assertGreater(self.moves[-1].x(), 100)

    def test_leftward_movement_selects_the_normal_orientation(self) -> None:
        position = QPoint(300, 120)

        def move(target: QPoint) -> None:
            nonlocal position
            position = target

        behavior = RandomWanderBehavior(
            lambda: position,
            lambda: self.size,
            move,
            lambda _position, _size: QRect(0, 0, 500, 400),
            lambda: self.now,
            lambda lower, _upper: lower,
            lambda: 0.5,
        )
        behavior.set_enabled(True)
        self.now = 9.0
        behavior.update(is_dragging=False, is_docked=False, cursor_position=QPoint(250, 200))
        self.now += 0.1
        behavior.update(
            is_dragging=False,
            is_docked=False,
            cursor_position=QPoint(250, 200),
            delta_seconds=0.1,
        )
        self.now += 0.15
        behavior.update(
            is_dragging=False,
            is_docked=False,
            cursor_position=QPoint(250, 200),
            delta_seconds=0.1,
        )

        self.assertTrue(behavior.is_moving)
        self.assertFalse(behavior.facing_right)

    def test_drag_or_docking_immediately_cancels_a_current_movement(self) -> None:
        self.behavior.set_enabled(True)
        self.now = 12.0
        self.behavior.update(is_dragging=False, is_docked=False, cursor_position=QPoint(250, 200))
        self.assertTrue(self.behavior.is_moving)

        self.behavior.update(is_dragging=True, is_docked=False)
        self.assertFalse(self.behavior.is_moving)
        self.assertEqual(self.moves, [])

        self.now += 0.1
        self.behavior.update(is_dragging=False, is_docked=True)
        self.assertFalse(self.behavior.is_moving)

    def test_observe_state_can_look_in_an_arbitrary_diagonal_direction(self) -> None:
        random_values = iter((0.0, 0.0, 0.125, 1.0, 1.0))
        behavior = RandomWanderBehavior(
            lambda: self.position,
            lambda: self.size,
            self.moves.append,
            lambda _position, _size: QRect(0, 0, 500, 400),
            lambda: self.now,
            lambda lower, upper: upper,
            lambda: next(random_values),
        )
        behavior.set_enabled(True)
        self.now = 1.2
        behavior.update(
            is_dragging=False,
            is_docked=False,
            cursor_position=QPoint(250, 200),
            delta_seconds=0.1,
        )
        look_x, look_y, look_weight = behavior.look_override

        self.assertGreater(look_x, 0.35)
        self.assertGreater(look_y, 0.35)
        self.assertAlmostEqual(look_x, look_y)
        self.assertGreater(look_weight, 0.5)

    def test_curious_activity_uses_neutral_expression(self) -> None:
        self.behavior.set_enabled(True)
        self.behavior._activity = ActivityKind.CURIOUS

        self.assertEqual(self.behavior.expression_name, "idle")


class CompleteInputPassthroughTests(unittest.TestCase):
    def test_full_passthrough_overrides_model_alpha_until_disabled(self) -> None:
        native_updates: list[bool] = []
        behavior = InputPassthroughBehavior(
            PetState(),
            lambda enabled: native_updates.append(enabled) or True,
        )

        behavior.set_full_passthrough(True)
        behavior.update_pointer(QPoint(10, 10))
        self.assertEqual(native_updates, [True])

        behavior.set_full_passthrough(False)
        self.assertEqual(native_updates, [True, False])


class ModelOrientationTests(unittest.TestCase):
    def test_horizontal_flip_composes_with_animated_x_scale(self) -> None:
        class LiveModelStub:
            def __init__(self) -> None:
                self.scales: list[float] = []

            def SetScaleX(self, scale: float) -> None:
                self.scales.append(scale)

        live_model = LiveModelStub()
        controller = ModelController(None)
        controller._model = live_model

        controller.set_horizontal_flip(True)
        controller.apply_model_transforms({"scale_x": 0.75})
        controller.set_horizontal_flip(False)

        self.assertEqual(live_model.scales, [-1.0, -0.75, 0.75])


if __name__ == "__main__":
    unittest.main()
