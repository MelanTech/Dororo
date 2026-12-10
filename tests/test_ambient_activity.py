"""Deterministic tests for autonomous activity scheduling and steering."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint

from dororo.behavior.activity.scheduler import ActivityScheduler
from dororo.behavior.activity.steering import SteeringMotion
from dororo.behavior.activity.types import ACTIVITY_PROFILES, ActivityKind


class ActivitySchedulerTests(unittest.TestCase):
    def test_shuffle_bag_avoids_immediate_repeats(self) -> None:
        scheduler = ActivityScheduler(
            ACTIVITY_PROFILES["lively"],
            random_integer=lambda _lower, upper: upper,
        )
        activities = [scheduler.next(index * 100.0, set(ActivityKind)) for index in range(12)]

        self.assertTrue(
            all(current is not previous for previous, current in zip(activities, activities[1:]))
        )
        self.assertIn(ActivityKind.ROAM, activities)
        self.assertIn(ActivityKind.OBSERVE, activities)

    def test_cooldown_temporarily_excludes_zoomies(self) -> None:
        scheduler = ActivityScheduler(
            ACTIVITY_PROFILES["playful"],
            random_integer=lambda _lower, upper: upper,
        )
        scheduler._select(ActivityKind.ZOOMIES, 0.0)

        activity = scheduler.next(1.0, {ActivityKind.ZOOMIES, ActivityKind.OBSERVE})

        self.assertIs(activity, ActivityKind.OBSERVE)


class SteeringMotionTests(unittest.TestCase):
    @staticmethod
    def _position_after_one_second(fps: int) -> int:
        position = QPoint(0, 0)

        def get_position() -> QPoint:
            return position

        def move_window(target: QPoint) -> None:
            nonlocal position
            position = target

        motion = SteeringMotion(get_position, move_window)
        motion.start(QPoint(300, 0), max_speed=150.0, acceleration=900.0)
        for _ in range(fps):
            motion.update(1.0 / fps)
        return position.x()

    def test_motion_is_nearly_frame_rate_independent(self) -> None:
        at_30_fps = self._position_after_one_second(30)
        at_120_fps = self._position_after_one_second(120)

        self.assertLessEqual(abs(at_30_fps - at_120_fps), 2)

    def test_motion_decelerates_and_stops_at_target(self) -> None:
        position = QPoint(0, 0)
        positions: list[QPoint] = []

        def get_position() -> QPoint:
            return position

        def move_window(target: QPoint) -> None:
            nonlocal position
            position = target
            positions.append(target)

        motion = SteeringMotion(get_position, move_window)
        motion.start(QPoint(180, 70), max_speed=160.0, acceleration=900.0)
        for _ in range(600):
            if motion.update(1.0 / 120.0):
                break

        self.assertFalse(motion.active)
        self.assertEqual(position, QPoint(180, 70))
        self.assertEqual(motion.speed, 0.0)
        self.assertLessEqual(
            abs(positions[-1].x() - positions[-2].x()),
            1,
        )
        self.assertLessEqual(
            abs(positions[-1].y() - positions[-2].y()),
            1,
        )

    def test_long_fast_move_does_not_spend_excess_time_easing(self) -> None:
        position = QPoint(0, 0)

        def get_position() -> QPoint:
            return position

        def move_window(target: QPoint) -> None:
            nonlocal position
            position = target

        motion = SteeringMotion(get_position, move_window)
        motion.start(
            QPoint(1000, 0),
            max_speed=300.0,
            acceleration=1200.0,
            slow_radius=72.0,
        )
        frame_count = 0
        while frame_count < 600 and not motion.update(1.0 / 120.0):
            frame_count += 1

        self.assertLess(frame_count / 120.0, 4.3)
        self.assertEqual(position, QPoint(1000, 0))

    def test_quadratic_path_curves_without_missing_final_target(self) -> None:
        position = QPoint(0, 0)
        positions: list[QPoint] = []

        def get_position() -> QPoint:
            return position

        def move_window(target: QPoint) -> None:
            nonlocal position
            position = target
            positions.append(target)

        motion = SteeringMotion(get_position, move_window)
        motion.start(
            QPoint(300, 0),
            max_speed=160.0,
            acceleration=900.0,
            slow_radius=48.0,
            control_point=QPoint(150, 100),
        )
        for _ in range(600):
            if motion.update(1.0 / 120.0):
                break

        self.assertEqual(position, QPoint(300, 0))
        self.assertGreater(max(point.y() for point in positions), 35)
        self.assertLessEqual(
            abs(positions[-1].x() - positions[-2].x()),
            1,
        )


if __name__ == "__main__":
    unittest.main()
