"""State and tuning definitions for autonomous desktop-pet activity."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ActivityKind(str, Enum):
    """Low-interruption activities available to the ambient behavior."""

    OBSERVE = "observe"
    ROAM = "roam"
    CURIOUS = "curious"
    FOLLOW = "follow"
    ZOOMIES = "zoomies"
    REST = "rest"


@dataclass(frozen=True)
class Range:
    """Inclusive floating-point range used for randomized timing."""

    minimum: float
    maximum: float


@dataclass(frozen=True)
class ActivityProfile:
    """Tuning values for one user-selectable activity intensity."""

    weights: tuple[tuple[ActivityKind, int], ...]
    initial_delay: Range
    observe_duration: Range
    roam_duration: Range
    roam_segment_duration: Range
    roam_pause_duration: Range
    curious_duration: Range
    follow_duration: Range
    zoomies_duration: Range
    rest_duration: Range
    walk_speed: float
    follow_speed: float
    run_speed: float
    acceleration: float


ACTIVITY_PROFILES = {
    "calm": ActivityProfile(
        weights=(
            (ActivityKind.OBSERVE, 6),
            (ActivityKind.ROAM, 4),
            (ActivityKind.CURIOUS, 1),
            (ActivityKind.REST, 4),
        ),
        initial_delay=Range(10.0, 18.0),
        observe_duration=Range(6.0, 12.0),
        roam_duration=Range(10.0, 18.0),
        roam_segment_duration=Range(1.5, 4.0),
        roam_pause_duration=Range(1.2, 2.8),
        curious_duration=Range(5.0, 8.0),
        follow_duration=Range(4.0, 6.0),
        zoomies_duration=Range(2.0, 3.0),
        rest_duration=Range(20.0, 45.0),
        walk_speed=90.0,
        follow_speed=120.0,
        run_speed=200.0,
        acceleration=700.0,
    ),
    "lively": ActivityProfile(
        weights=(
            (ActivityKind.OBSERVE, 4),
            (ActivityKind.ROAM, 5),
            (ActivityKind.CURIOUS, 3),
            (ActivityKind.FOLLOW, 2),
            (ActivityKind.ZOOMIES, 1),
            (ActivityKind.REST, 2),
        ),
        initial_delay=Range(6.0, 12.0),
        observe_duration=Range(4.0, 9.0),
        roam_duration=Range(12.0, 24.0),
        roam_segment_duration=Range(1.0, 4.5),
        roam_pause_duration=Range(0.7, 1.8),
        curious_duration=Range(5.0, 9.0),
        follow_duration=Range(5.0, 8.0),
        zoomies_duration=Range(2.0, 4.0),
        rest_duration=Range(15.0, 35.0),
        walk_speed=135.0,
        follow_speed=180.0,
        run_speed=260.0,
        acceleration=950.0,
    ),
    "playful": ActivityProfile(
        weights=(
            (ActivityKind.OBSERVE, 2),
            (ActivityKind.ROAM, 4),
            (ActivityKind.CURIOUS, 3),
            (ActivityKind.FOLLOW, 3),
            (ActivityKind.ZOOMIES, 2),
            (ActivityKind.REST, 1),
        ),
        initial_delay=Range(3.0, 7.0),
        observe_duration=Range(2.5, 6.0),
        roam_duration=Range(15.0, 28.0),
        roam_segment_duration=Range(0.8, 4.0),
        roam_pause_duration=Range(0.4, 1.2),
        curious_duration=Range(5.0, 10.0),
        follow_duration=Range(6.0, 10.0),
        zoomies_duration=Range(2.5, 5.0),
        rest_duration=Range(10.0, 25.0),
        walk_speed=155.0,
        follow_speed=210.0,
        run_speed=300.0,
        acceleration=1200.0,
    ),
}

ACTIVITY_STYLES = tuple(ACTIVITY_PROFILES)
