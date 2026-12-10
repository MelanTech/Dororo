"""Ambient activity state machine for a lively but non-disruptive desktop pet."""

from __future__ import annotations

from collections.abc import Callable
from math import cos, exp, hypot, pi, sin
from random import randint, random
from time import monotonic

from PySide6.QtCore import QPoint, QRect, QSize

from dororo.behavior.activity.scheduler import ActivityScheduler
from dororo.behavior.activity.steering import SteeringMotion
from dororo.behavior.activity.types import (
    ACTIVITY_PROFILES,
    ACTIVITY_STYLES,
    ActivityKind,
    Range,
)

TARGET_CANDIDATE_COUNT = 6
TARGET_MARGIN = 24
CURSOR_AVOID_RADIUS = 120.0
CURVE_MIN_DISTANCE = 160.0
CURVE_CHANCE = 0.7
CURVE_OFFSET_RATIO = Range(0.12, 0.28)
CURVE_MAX_OFFSET = 120.0
CURIOUS_DISTANCE = Range(140.0, 220.0)
FOLLOW_DISTANCE = Range(140.0, 220.0)
FOLLOW_FLEE_DISTANCE = 70.0
FOLLOW_FLEE_TRAVEL = 180.0
FOLLOW_DEADBAND = 35.0
FOLLOW_RETARGET_SECONDS = 0.2
ORIENTATION_SPEED_THRESHOLD = 20.0
ORIENTATION_HOLD_SECONDS = 0.12
RESUME_DELAY = Range(3.0, 6.0)
LOOK_DELAY = Range(1.2, 3.5)
LOOK_HOLD = Range(0.7, 1.5)
LOOK_RESPONSE = 8.0
LOOK_DISTANCE = Range(0.8, 1.0)
LOOK_BLEND_WEIGHT = 1.0

_EXPRESSIONS = {
    ActivityKind.OBSERVE: "idle",
    ActivityKind.ROAM: "idle",
    ActivityKind.CURIOUS: "idle",
    ActivityKind.FOLLOW: "idle",
    ActivityKind.ZOOMIES: "idle",
    ActivityKind.REST: "resting",
}


class AmbientActivityBehavior:
    """Schedule and execute varied autonomous activities inside one screen."""

    def __init__(
        self,
        get_window_position: Callable[[], QPoint],
        get_window_size: Callable[[], QSize],
        move_window: Callable[[QPoint], None],
        get_available_geometry: Callable[[QPoint, QSize], QRect | None],
        clock: Callable[[], float] = monotonic,
        random_integer: Callable[[int, int], int] = randint,
        random_float: Callable[[], float] = random,
        style: str = "lively",
    ) -> None:
        self.enabled = False
        self._get_window_position = get_window_position
        self._get_window_size = get_window_size
        self._get_available_geometry = get_available_geometry
        self._clock = clock
        self._random_float = random_float
        self._style = _normalize_style(style)
        self._profile = ACTIVITY_PROFILES[self._style]
        self._scheduler = ActivityScheduler(self._profile, random_integer)
        self._motion = SteeringMotion(get_window_position, move_window)
        self._activity = ActivityKind.OBSERVE
        self._deadline = 0.0
        self._pause_until: float | None = None
        self._blocked = False
        self._cursor_position: QPoint | None = None
        self._cursor_anchor: QPoint | None = None
        self._next_retarget_at = 0.0
        self._preferred_distance = 180.0
        self._last_direction: tuple[float, float] | None = None
        self._facing_right: bool | None = None
        self._pending_facing_right: bool | None = None
        self._pending_facing_since = 0.0
        self._look_x = 0.0
        self._look_y = 0.0
        self._look_target_x = 0.0
        self._look_target_y = 0.0
        self._look_weight = 0.0
        self._look_target_weight = 0.0
        self._looking_around = False
        self._next_look_at = 0.0

    @property
    def activity(self) -> ActivityKind:
        """Current autonomous activity."""
        return self._activity

    @property
    def expression_name(self) -> str:
        """Semantic expression requested by the current activity."""
        return _EXPRESSIONS[self._activity]

    @property
    def is_moving(self) -> bool:
        """Whether the motion controller currently has an active destination."""
        return self._motion.active

    @property
    def facing_right(self) -> bool | None:
        """Stable horizontal orientation inferred from actual velocity."""
        return self._facing_right

    @property
    def movement_speed_scale(self) -> float:
        """Animation playback scale derived from activity and actual speed."""
        if not self.is_moving:
            return 1.0
        reference = max(1.0, self._profile.walk_speed)
        return max(0.7, min(1.5, self._motion.speed / reference))

    @property
    def look_override(self) -> tuple[float, float, float]:
        """Return a smooth autonomous head target and its blend weight."""
        return (self._look_x, self._look_y, self._look_weight)

    @property
    def style(self) -> str:
        return self._style

    def set_style(self, style: str) -> None:
        """Apply one of the configured activity intensity profiles."""
        style = _normalize_style(style)
        if style == self._style:
            return
        self._style = style
        self._profile = ACTIVITY_PROFILES[style]
        self._scheduler.set_profile(self._profile)

    def set_enabled(self, enabled: bool) -> None:
        """Enable autonomous activity or stop it immediately."""
        enabled = bool(enabled)
        if self.enabled == enabled:
            return
        self.enabled = enabled
        self._motion.cancel()
        self._pause_until = None
        self._blocked = False
        if enabled:
            now = self._clock()
            self._enter(ActivityKind.OBSERVE, now, duration=self._profile.initial_delay)

    def clear_facing_direction(self) -> None:
        """Forget retained movement direction after docking resets orientation."""
        self._facing_right = None
        self._pending_facing_right = None

    def update(
        self,
        is_dragging: bool,
        is_docked: bool,
        cursor_position: QPoint | None = None,
        delta_seconds: float = 1.0 / 60.0,
    ) -> None:
        """Advance the active task while respecting user-controlled interruptions."""
        self._cursor_position = cursor_position
        if not self.enabled:
            self._motion.cancel()
            return
        now = self._clock()
        if is_dragging or is_docked:
            if not self._blocked:
                self._motion.cancel()
                self._blocked = True
            self._look_target_weight = 0.0
            self._update_look_pose(delta_seconds)
            return
        if self._blocked:
            self._blocked = False
            self._enter(ActivityKind.OBSERVE, now, duration=RESUME_DELAY)

        self._update_look_schedule(now)
        self._update_look_pose(delta_seconds)
        if self._activity in {ActivityKind.OBSERVE, ActivityKind.REST}:
            if now >= self._deadline:
                self._choose_next(now)
            return
        if now >= self._deadline:
            self._choose_next(now)
            return
        if self._activity is ActivityKind.ROAM:
            self._update_roam(now, delta_seconds)
        elif self._activity is ActivityKind.CURIOUS:
            self._update_curious(now, delta_seconds)
        elif self._activity is ActivityKind.FOLLOW:
            self._update_follow(now, delta_seconds)
        elif self._activity is ActivityKind.ZOOMIES:
            if self._advance_motion(now, delta_seconds):
                self._start_roam_segment(self._profile.run_speed)

    def _choose_next(self, now: float) -> None:
        eligible = set(ActivityKind)
        if self._cursor_position is None:
            eligible -= {ActivityKind.CURIOUS, ActivityKind.FOLLOW}
        self._enter(self._scheduler.next(now, eligible), now)

    def _enter(
        self,
        activity: ActivityKind,
        now: float,
        *,
        duration: Range | None = None,
    ) -> None:
        self._activity = activity
        self._pause_until = None
        profile = self._profile
        duration_range = duration
        if duration_range is None:
            duration_range = {
                ActivityKind.OBSERVE: profile.observe_duration,
                ActivityKind.ROAM: profile.roam_duration,
                ActivityKind.CURIOUS: profile.curious_duration,
                ActivityKind.FOLLOW: profile.follow_duration,
                ActivityKind.ZOOMIES: profile.zoomies_duration,
                ActivityKind.REST: profile.rest_duration,
            }[activity]
        else:
            self._scheduler.mark_current(activity)
        self._deadline = now + self._between(duration_range)

        if activity in {ActivityKind.OBSERVE, ActivityKind.REST}:
            self._motion.cancel()
            self._looking_around = False
            self._look_target_weight = 0.0
            self._next_look_at = now + self._between(LOOK_DELAY)
        elif activity is ActivityKind.ROAM:
            self._look_target_weight = 0.0
            self._start_roam_segment(profile.walk_speed)
        elif activity is ActivityKind.CURIOUS:
            self._look_target_weight = 0.0
            self._cursor_anchor = self._cursor_position
            self._start_cursor_approach(profile.follow_speed)
            self._next_retarget_at = now + FOLLOW_RETARGET_SECONDS
        elif activity is ActivityKind.FOLLOW:
            self._look_target_weight = 0.0
            self._preferred_distance = self._between(FOLLOW_DISTANCE)
            self._start_follow_target(profile.follow_speed)
            self._next_retarget_at = now + FOLLOW_RETARGET_SECONDS
        else:
            self._look_target_weight = 0.0
            self._start_roam_segment(profile.run_speed)

    def _update_roam(self, now: float, delta_seconds: float) -> None:
        if self._pause_until is not None:
            if now >= self._pause_until:
                self._pause_until = None
                self._start_roam_segment(self._profile.walk_speed)
            return
        if self._advance_motion(now, delta_seconds):
            self._pause_until = now + self._between(self._profile.roam_pause_duration)

    def _update_curious(self, now: float, delta_seconds: float) -> None:
        if (
            self._cursor_position is not None
            and self._cursor_anchor is not None
            and now >= self._next_retarget_at
            and _point_distance(self._cursor_position, self._cursor_anchor) > 70.0
        ):
            self._cursor_anchor = self._cursor_position
            self._start_cursor_approach(self._profile.follow_speed, preserve_velocity=True)
            self._next_retarget_at = now + FOLLOW_RETARGET_SECONDS
        self._advance_motion(now, delta_seconds)

    def _update_follow(self, now: float, delta_seconds: float) -> None:
        if now >= self._next_retarget_at:
            self._start_follow_target(self._profile.follow_speed, preserve_velocity=True)
            self._next_retarget_at = now + FOLLOW_RETARGET_SECONDS
        self._advance_motion(now, delta_seconds)

    def _advance_motion(self, now: float, delta_seconds: float) -> bool:
        reached = self._motion.update(delta_seconds)
        self._update_facing(now)
        return reached

    def _start_roam_segment(self, speed: float) -> None:
        origin = self._get_window_position()
        size = self._get_window_size()
        geometry = self._get_available_geometry(origin, size)
        if geometry is None:
            self._motion.cancel()
            return
        segment_seconds = self._between(self._profile.roam_segment_duration)
        target = self._select_roam_target(
            origin,
            geometry,
            size,
            maximum_distance=max(120.0, speed * segment_seconds),
        )
        control_point = self._curve_control_point(origin, target, geometry, size)
        self._start_motion(target, speed=speed, control_point=control_point)

    def _start_cursor_approach(self, speed: float, *, preserve_velocity: bool = False) -> None:
        if self._cursor_position is None:
            self._motion.cancel()
            return
        target = self._cursor_relative_target(self._between(CURIOUS_DISTANCE))
        self._start_motion(target, speed=speed, preserve_velocity=preserve_velocity)

    def _start_follow_target(self, speed: float, *, preserve_velocity: bool = False) -> None:
        if self._cursor_position is None:
            self._motion.cancel()
            return
        position = self._get_window_position()
        size = self._get_window_size()
        center = QPoint(position.x() + size.width() // 2, position.y() + size.height() // 2)
        distance = _point_distance(center, self._cursor_position)
        flee = distance < FOLLOW_FLEE_DISTANCE
        if not flee and abs(distance - self._preferred_distance) <= FOLLOW_DEADBAND:
            self._motion.cancel()
            return
        desired_distance = FOLLOW_FLEE_TRAVEL if flee else self._preferred_distance
        target = self._cursor_relative_target(desired_distance)
        target_speed = self._profile.run_speed if flee else speed
        self._start_motion(target, speed=target_speed, preserve_velocity=preserve_velocity)

    def _start_motion(
        self,
        target: QPoint | None,
        *,
        speed: float,
        preserve_velocity: bool = False,
        control_point: QPoint | None = None,
    ) -> None:
        if target is None:
            self._motion.cancel()
            return
        if preserve_velocity and self._motion.active:
            self._motion.retarget(
                target,
                max_speed=speed,
                acceleration=self._profile.acceleration,
            )
            return
        self._motion.start(
            target,
            max_speed=speed,
            acceleration=self._profile.acceleration,
            slow_radius=max(48.0, min(72.0, speed * 0.24)),
            control_point=control_point,
        )

    def _curve_control_point(
        self,
        origin: QPoint,
        target: QPoint,
        geometry: QRect,
        size: QSize,
    ) -> QPoint | None:
        delta_x = target.x() - origin.x()
        delta_y = target.y() - origin.y()
        distance = hypot(delta_x, delta_y)
        if distance < CURVE_MIN_DISTANCE or self._random_float() > CURVE_CHANCE:
            return None
        perpendicular_x = -delta_y / distance
        perpendicular_y = delta_x / distance
        direction = -1.0 if self._random_float() < 0.5 else 1.0
        offset = min(CURVE_MAX_OFFSET, distance * self._between(CURVE_OFFSET_RATIO))
        midpoint_x = (origin.x() + target.x()) / 2.0
        midpoint_y = (origin.y() + target.y()) / 2.0
        return _clamp_target(
            QPoint(
                round(midpoint_x + perpendicular_x * offset * direction),
                round(midpoint_y + perpendicular_y * offset * direction),
            ),
            geometry,
            size,
            margin=TARGET_MARGIN,
        )

    def _cursor_relative_target(self, distance: float) -> QPoint | None:
        cursor = self._cursor_position
        if cursor is None:
            return None
        position = self._get_window_position()
        size = self._get_window_size()
        geometry = self._get_available_geometry(position, size)
        if geometry is None:
            return None
        center_x = position.x() + size.width() / 2.0
        center_y = position.y() + size.height() / 2.0
        away_x = center_x - cursor.x()
        away_y = center_y - cursor.y()
        magnitude = hypot(away_x, away_y)
        if magnitude < 1.0:
            away_x = -1.0 if self._random_float() < 0.5 else 1.0
            away_y = 0.0
            magnitude = 1.0
        target_center_x = cursor.x() + away_x / magnitude * distance
        target_center_y = cursor.y() + away_y / magnitude * distance
        return _clamp_target(
            QPoint(
                round(target_center_x - size.width() / 2.0),
                round(target_center_y - size.height() / 2.0),
            ),
            geometry,
            size,
        )

    def _select_roam_target(
        self,
        origin: QPoint,
        geometry: QRect,
        size: QSize,
        *,
        maximum_distance: float,
    ) -> QPoint:
        candidates: list[tuple[float, QPoint]] = []
        minimum_distance = min(160.0, maximum_distance * 0.45)
        for _ in range(TARGET_CANDIDATE_COUNT):
            angle = self._random_float() * 2.0 * pi
            distance = minimum_distance + self._random_float() * (
                maximum_distance - minimum_distance
            )
            target = _clamp_target(
                QPoint(
                    round(origin.x() + cos(angle) * distance),
                    round(origin.y() + sin(angle) * distance),
                ),
                geometry,
                size,
                margin=TARGET_MARGIN,
            )
            delta_x = target.x() - origin.x()
            delta_y = target.y() - origin.y()
            actual_distance = hypot(delta_x, delta_y)
            score = actual_distance
            if self._last_direction is not None and actual_distance > 0.0:
                score += (
                    delta_x / actual_distance * self._last_direction[0]
                    + delta_y / actual_distance * self._last_direction[1]
                ) * 80.0
            if self._cursor_position is not None:
                target_center = QPoint(
                    target.x() + size.width() // 2,
                    target.y() + size.height() // 2,
                )
                if _point_distance(target_center, self._cursor_position) < CURSOR_AVOID_RADIUS:
                    score -= 500.0
            candidates.append((score, target))
        target = max(candidates, key=lambda candidate: candidate[0])[1]
        delta_x = target.x() - origin.x()
        delta_y = target.y() - origin.y()
        distance = hypot(delta_x, delta_y)
        if distance > 0.0:
            self._last_direction = (delta_x / distance, delta_y / distance)
        return target

    def _update_facing(self, now: float) -> None:
        velocity = self._motion.horizontal_velocity
        if abs(velocity) < ORIENTATION_SPEED_THRESHOLD:
            self._pending_facing_right = None
            return
        candidate = velocity > 0.0
        if candidate == self._facing_right:
            self._pending_facing_right = None
            return
        if candidate != self._pending_facing_right:
            self._pending_facing_right = candidate
            self._pending_facing_since = now
            return
        if now - self._pending_facing_since >= ORIENTATION_HOLD_SECONDS:
            self._facing_right = candidate
            self._pending_facing_right = None

    def _update_look_schedule(self, now: float) -> None:
        if self._activity not in {ActivityKind.OBSERVE, ActivityKind.REST}:
            self._looking_around = False
            self._look_target_weight = 0.0
            return
        if now < self._next_look_at:
            return
        if self._looking_around:
            self._looking_around = False
            self._look_target_weight = 0.0
            self._next_look_at = now + self._between(LOOK_DELAY)
            return
        self._looking_around = True
        angle = self._random_float() * 2.0 * pi
        magnitude = self._between(LOOK_DISTANCE)
        self._look_target_x = cos(angle) * magnitude
        self._look_target_y = sin(angle) * magnitude
        self._look_target_weight = LOOK_BLEND_WEIGHT
        self._next_look_at = now + self._between(LOOK_HOLD)

    def _update_look_pose(self, delta_seconds: float) -> None:
        smoothing = 1.0 - exp(-LOOK_RESPONSE * max(0.0, min(0.1, delta_seconds)))
        self._look_x += (self._look_target_x - self._look_x) * smoothing
        self._look_y += (self._look_target_y - self._look_y) * smoothing
        self._look_weight += (self._look_target_weight - self._look_weight) * smoothing
        if self._look_weight < 0.001 and self._look_target_weight == 0.0:
            self._look_weight = 0.0

    def _between(self, value_range: Range) -> float:
        progress = max(0.0, min(1.0, self._random_float()))
        return value_range.minimum + (value_range.maximum - value_range.minimum) * progress


def _normalize_style(style: str) -> str:
    return style if style in ACTIVITY_STYLES else "lively"


def _point_distance(first: QPoint, second: QPoint) -> float:
    return hypot(first.x() - second.x(), first.y() - second.y())


def _clamp_target(
    target: QPoint,
    geometry: QRect,
    size: QSize,
    *,
    margin: int = 0,
) -> QPoint:
    minimum_x = geometry.left() + margin
    minimum_y = geometry.top() + margin
    maximum_x = geometry.right() - size.width() + 1 - margin
    maximum_y = geometry.bottom() - size.height() + 1 - margin
    if maximum_x < minimum_x:
        minimum_x = maximum_x = geometry.left()
    if maximum_y < minimum_y:
        minimum_y = maximum_y = geometry.top()
    return QPoint(
        max(minimum_x, min(maximum_x, target.x())),
        max(minimum_y, min(maximum_y, target.y())),
    )
