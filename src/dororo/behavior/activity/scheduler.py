"""Weighted non-repeating activity scheduling."""

from __future__ import annotations

from collections.abc import Callable, Collection
from random import randint

from dororo.behavior.activity.types import ActivityKind, ActivityProfile

ACTIVITY_COOLDOWNS = {
    ActivityKind.CURIOUS: 15.0,
    ActivityKind.FOLLOW: 30.0,
    ActivityKind.ZOOMIES: 90.0,
    ActivityKind.REST: 25.0,
}


class ActivityScheduler:
    """Draw activities from a weighted shuffle bag while enforcing cooldowns."""

    def __init__(
        self,
        profile: ActivityProfile,
        random_integer: Callable[[int, int], int] = randint,
    ) -> None:
        self._random_integer = random_integer
        self._profile = profile
        self._bag: list[ActivityKind] = []
        self._cursor = 0
        self._last: ActivityKind | None = None
        self._cooldown_until: dict[ActivityKind, float] = {}
        self.set_profile(profile)

    def set_profile(self, profile: ActivityProfile) -> None:
        """Replace weights and reshuffle future selections."""
        self._profile = profile
        self._bag = [
            activity for activity, weight in profile.weights for _ in range(max(0, weight))
        ]
        self._shuffle()
        self._cursor = 0

    def mark_current(self, activity: ActivityKind) -> None:
        """Record an externally selected state for repeat prevention."""
        self._last = activity

    def next(
        self,
        now: float,
        eligible: Collection[ActivityKind],
    ) -> ActivityKind:
        """Return an eligible activity without immediately repeating the last one."""
        eligible_set = set(eligible)
        attempts = max(1, len(self._bag))
        fallback: ActivityKind | None = None
        for _ in range(attempts):
            activity = self._draw()
            if activity not in eligible_set:
                continue
            if now < self._cooldown_until.get(activity, 0.0):
                continue
            if activity is self._last:
                fallback = activity
                continue
            return self._select(activity, now)
        if fallback is not None:
            return self._select(fallback, now)
        if ActivityKind.OBSERVE in eligible_set:
            return self._select(ActivityKind.OBSERVE, now)
        return self._select(next(iter(eligible_set)), now)

    def _select(self, activity: ActivityKind, now: float) -> ActivityKind:
        self._last = activity
        cooldown = ACTIVITY_COOLDOWNS.get(activity)
        if cooldown is not None:
            self._cooldown_until[activity] = now + cooldown
        return activity

    def _draw(self) -> ActivityKind:
        if not self._bag:
            return ActivityKind.OBSERVE
        if self._cursor >= len(self._bag):
            self._shuffle()
            self._cursor = 0
        activity = self._bag[self._cursor]
        self._cursor += 1
        return activity

    def _shuffle(self) -> None:
        for index in range(len(self._bag) - 1, 0, -1):
            swap_index = self._random_integer(0, index)
            self._bag[index], self._bag[swap_index] = (
                self._bag[swap_index],
                self._bag[index],
            )
