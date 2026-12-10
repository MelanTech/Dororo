"""Acceleration-limited movement for autonomous window activities."""

from __future__ import annotations

from collections.abc import Callable
from math import hypot

from PySide6.QtCore import QPoint

CURVE_POINT_SPACING = 36.0
MIN_CURVE_SEGMENTS = 6
MAX_CURVE_SEGMENTS = 18
WAYPOINT_LOOKAHEAD = 24.0


class SteeringMotion:
    """Move a window toward targets with acceleration and arrival deceleration."""

    def __init__(
        self,
        get_position: Callable[[], QPoint],
        move_window: Callable[[QPoint], None],
    ) -> None:
        self._get_position = get_position
        self._move_window = move_window
        self._x = 0.0
        self._y = 0.0
        self._velocity_x = 0.0
        self._velocity_y = 0.0
        self._target_x = 0.0
        self._target_y = 0.0
        self._max_speed = 0.0
        self._acceleration = 0.0
        self._slow_radius = 120.0
        self._arrival_radius = 10.0
        self._waypoints: list[tuple[float, float]] = []
        self._waypoint_index = 0
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    @property
    def speed(self) -> float:
        return hypot(self._velocity_x, self._velocity_y)

    @property
    def horizontal_velocity(self) -> float:
        return self._velocity_x

    def start(
        self,
        target: QPoint,
        *,
        max_speed: float,
        acceleration: float,
        slow_radius: float = 120.0,
        arrival_radius: float = 0.75,
        control_point: QPoint | None = None,
    ) -> None:
        """Start from the actual window position and steer toward a target."""
        position = self._get_position()
        self._x = float(position.x())
        self._y = float(position.y())
        self._velocity_x = 0.0
        self._velocity_y = 0.0
        self._max_speed = max(1.0, float(max_speed))
        self._acceleration = max(1.0, float(acceleration))
        self._slow_radius = max(float(arrival_radius), float(slow_radius))
        self._arrival_radius = max(0.25, float(arrival_radius))
        self._set_path(position, target, control_point)
        self._active = True

    def retarget(
        self,
        target: QPoint,
        *,
        max_speed: float | None = None,
        acceleration: float | None = None,
    ) -> None:
        """Change destination without discarding current velocity."""
        self._waypoints = [(float(target.x()), float(target.y()))]
        self._waypoint_index = 0
        self._target_x, self._target_y = self._waypoints[0]
        if max_speed is not None:
            self._max_speed = max(1.0, float(max_speed))
        if acceleration is not None:
            self._acceleration = max(1.0, float(acceleration))

    def cancel(self) -> None:
        """Stop movement immediately and synchronize with the actual window."""
        position = self._get_position()
        self._x = float(position.x())
        self._y = float(position.y())
        self._velocity_x = 0.0
        self._velocity_y = 0.0
        self._waypoints = []
        self._waypoint_index = 0
        self._active = False

    def update(self, delta_seconds: float) -> bool:
        """Advance movement and report whether the destination was reached."""
        if not self._active:
            return True
        delta_seconds = max(0.0, min(0.1, float(delta_seconds)))
        self._advance_nearby_waypoints()
        delta_x = self._target_x - self._x
        delta_y = self._target_y - self._y
        distance = hypot(delta_x, delta_y)
        final_waypoint = self._waypoint_index >= len(self._waypoints) - 1
        if final_waypoint and distance <= self._arrival_radius:
            self._finish()
            return True

        direction_x = delta_x / distance if distance > 0.0 else 0.0
        direction_y = delta_y / distance if distance > 0.0 else 0.0
        arrival_factor = min(1.0, distance / self._slow_radius) if final_waypoint else 1.0
        desired_speed = min(
            self._max_speed,
            max(18.0, self._max_speed * arrival_factor),
        )
        desired_velocity_x = direction_x * desired_speed
        desired_velocity_y = direction_y * desired_speed
        self._velocity_x, self._velocity_y = _move_vector_toward(
            self._velocity_x,
            self._velocity_y,
            desired_velocity_x,
            desired_velocity_y,
            self._acceleration * delta_seconds,
        )

        step_x = self._velocity_x * delta_seconds
        step_y = self._velocity_y * delta_seconds
        if (
            final_waypoint
            and step_x * delta_x + step_y * delta_y > 0.0
            and hypot(step_x, step_y) >= distance
        ):
            self._finish()
            return True

        self._x += step_x
        self._y += step_y
        self._move_window(QPoint(round(self._x), round(self._y)))
        return False

    def _set_path(
        self,
        start: QPoint,
        target: QPoint,
        control_point: QPoint | None,
    ) -> None:
        if control_point is None:
            self._waypoints = [(float(target.x()), float(target.y()))]
        else:
            distance = hypot(target.x() - start.x(), target.y() - start.y())
            segment_count = max(
                MIN_CURVE_SEGMENTS,
                min(MAX_CURVE_SEGMENTS, round(distance / CURVE_POINT_SPACING)),
            )
            self._waypoints = [
                _quadratic_bezier(start, control_point, target, index / segment_count)
                for index in range(1, segment_count + 1)
            ]
        self._waypoint_index = 0
        self._target_x, self._target_y = self._waypoints[0]

    def _advance_nearby_waypoints(self) -> None:
        while self._waypoint_index < len(self._waypoints) - 1:
            distance = hypot(self._target_x - self._x, self._target_y - self._y)
            if distance > WAYPOINT_LOOKAHEAD:
                return
            self._waypoint_index += 1
            self._target_x, self._target_y = self._waypoints[self._waypoint_index]

    def _finish(self) -> None:
        self._x = self._target_x
        self._y = self._target_y
        self._velocity_x = 0.0
        self._velocity_y = 0.0
        self._waypoints = []
        self._waypoint_index = 0
        self._active = False
        self._move_window(QPoint(round(self._x), round(self._y)))


def _move_vector_toward(
    x: float,
    y: float,
    target_x: float,
    target_y: float,
    maximum_delta: float,
) -> tuple[float, float]:
    delta_x = target_x - x
    delta_y = target_y - y
    distance = hypot(delta_x, delta_y)
    if distance <= maximum_delta or distance == 0.0:
        return (target_x, target_y)
    scale = maximum_delta / distance
    return (x + delta_x * scale, y + delta_y * scale)


def _quadratic_bezier(
    start: QPoint,
    control: QPoint,
    end: QPoint,
    progress: float,
) -> tuple[float, float]:
    inverse = 1.0 - progress
    return (
        inverse * inverse * start.x()
        + 2.0 * inverse * progress * control.x()
        + progress * progress * end.x(),
        inverse * inverse * start.y()
        + 2.0 * inverse * progress * control.y()
        + progress * progress * end.y(),
    )
