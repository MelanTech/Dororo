"""Deterministic scalar sampling for Dororo animation tracks."""

from __future__ import annotations

from bisect import bisect_right

from dororo.animation.types import AnimationTrack, InterpolationType, Keyframe


def sample_track(track: AnimationTrack, time_seconds: float) -> float:
    """Sample a track at one clip-local timestamp."""
    keys = track.keys
    if len(keys) == 1 or time_seconds <= keys[0].time:
        return keys[0].value
    if time_seconds >= keys[-1].time:
        return keys[-1].value

    index = bisect_right([key.time for key in keys], time_seconds) - 1
    start = keys[index]
    end = keys[index + 1]
    interpolation = start.interpolation
    if interpolation.type is InterpolationType.HOLD:
        return start.value
    if interpolation.type is InterpolationType.JUMP:
        return end.value
    if interpolation.type is InterpolationType.CUBIC_BEZIER:
        assert interpolation.control1 is not None
        assert interpolation.control2 is not None
        return _sample_cubic_bezier(
            start,
            end,
            interpolation.control1,
            interpolation.control2,
            time_seconds,
        )

    progress = (time_seconds - start.time) / (end.time - start.time)
    return _lerp(start.value, end.value, progress)


def _sample_cubic_bezier(
    start: Keyframe,
    end: Keyframe,
    control1: tuple[float, float],
    control2: tuple[float, float],
    time_seconds: float,
) -> float:
    """Invert the Bezier time axis, then sample its value axis."""
    low = 0.0
    high = 1.0
    progress = 0.5
    for _ in range(24):
        progress = (low + high) / 2.0
        sampled_time = _cubic(
            start.time,
            control1[0],
            control2[0],
            end.time,
            progress,
        )
        if sampled_time < time_seconds:
            low = progress
        else:
            high = progress
    return _cubic(
        start.value,
        control1[1],
        control2[1],
        end.value,
        progress,
    )


def _cubic(start: float, control1: float, control2: float, end: float, t: float) -> float:
    inverse = 1.0 - t
    return (
        inverse * inverse * inverse * start
        + 3.0 * inverse * inverse * t * control1
        + 3.0 * inverse * t * t * control2
        + t * t * t * end
    )


def _lerp(start: float, end: float, progress: float) -> float:
    return start + (end - start) * progress
