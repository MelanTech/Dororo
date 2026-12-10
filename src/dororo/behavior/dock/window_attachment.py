"""Attach the pet window to external application windows and follow them efficiently."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QSize

from dororo.behavior.constants import DockConstants, WindowAttachmentConstants
from dororo.behavior.dock.screen_edge_dock import ScreenEdgeDockBehavior
from dororo.behavior.dock.state import DockEdge, DockState
from dororo.platform.window_attachment_native import WindowAttachmentNative
from dororo.platform.window_query import ExternalWindow, WindowBounds, WindowQueryService


@dataclass(frozen=True)
class WindowAttachmentCandidate:
    """One valid attachment between the pet and an external window edge."""

    window: ExternalWindow
    target_edge: DockEdge
    presentation_edge: DockEdge
    enter_depth: int


class WindowAttachmentBehavior:
    """Resolve drag attachment and follow a selected external application window."""

    def __init__(
        self,
        state: DockState,
        screen_edge_dock: ScreenEdgeDockBehavior,
        query_service: WindowQueryService,
        get_window_size: Callable[[], QSize],
        move_window: Callable[[QPoint], None],
        set_hidden: Callable[[bool], None],
        native_window: WindowAttachmentNative,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.enabled = True
        self._state = state
        self._screen_edge_dock = screen_edge_dock
        self._query_service = query_service
        self._get_window_size = get_window_size
        self._move_window = move_window
        self._set_hidden = set_hidden
        self._native_window = native_window
        self._clock = clock
        self._drag_snapshot: list[ExternalWindow] = []
        self._latched_candidate: WindowAttachmentCandidate | None = None
        self._latch_frames_remaining = 0
        self._drag_started_attachment: tuple[int, DockEdge] | None = None
        self._unsnap_until = 0.0
        self._next_occlusion_query_at = 0.0
        self._unavailable_polls = 0
        self._hidden = False
        self._last_applied_position: QPoint | None = None
        self._last_target_bounds: WindowBounds | None = None

    @property
    def is_attached(self) -> bool:
        """Whether this behavior currently follows an external window."""
        return self._state.is_window_attached

    def begin_drag(self) -> None:
        """Capture windows once for efficient candidate lookup during the drag."""
        if not self.enabled:
            return
        if self._state.is_window_attached and self._state.target_window_id is not None:
            self._drag_started_attachment = (
                self._state.target_window_id,
                self._state.target_window_edge,
            )
        else:
            self._drag_started_attachment = None
        self._drag_snapshot = self._query_service.list_windows()
        self._latched_candidate = None
        self._latch_frames_remaining = 0
        self._native_window.set_active(False)
        self._native_window.restore_window_level()
        self._show()

    def resolve_position(self, candidate_position: QPoint) -> QPoint:
        """Choose external-window attachment before falling back to screen-edge docking."""
        was_window_attached = self._state.is_window_attached
        screen_position = self._screen_edge_dock.snap(candidate_position)
        if not self.enabled or self._clock() < self._unsnap_until:
            if was_window_attached:
                self._release_window_attachment()
            return screen_position

        candidate = self._find_drag_candidate(candidate_position)
        if candidate is not None and self._is_dragging_away_from_start(candidate):
            candidate = None
        if candidate is None:
            candidate = self._latched_drag_candidate(candidate_position)
        if candidate is None:
            if was_window_attached:
                self._release_window_attachment()
            return screen_position

        self._attach(candidate, candidate_position)
        attached_position = self._follow_position(candidate.window.bounds)
        self._last_applied_position = QPoint(attached_position)
        return attached_position

    def end_drag(self) -> None:
        """Release the drag-only window snapshot after the final resolved position."""
        self._drag_snapshot = []
        self._latched_candidate = None
        self._latch_frames_remaining = 0
        self._drag_started_attachment = None

    def update(self, is_dragging: bool) -> None:
        """Follow an attached target at a bounded query rate outside active drags."""
        if not self.enabled or is_dragging or not self._state.is_window_attached:
            return

        if self._native_window.consume_space_change():
            self._hide()

        target_id = self._state.target_window_id
        if target_id is None:
            self._detach()
            return

        target = self._query_service.get_window(target_id)
        if target is None:
            if self._query_service.window_exists(target_id):
                self._handle_temporarily_unavailable()
            else:
                self._detach()
            return

        if not target.is_attachable:
            self._handle_temporarily_unavailable()
            return

        self._unavailable_polls = 0
        self._last_target_bounds = target.bounds
        self._show()
        now = self._clock()
        self._update_target_occlusion(target, now)
        self._move_to(self._follow_position(target.bounds))

    def reset(self) -> None:
        """Explicitly cancel an attachment and restore window visibility."""
        self._detach()

    def realign_after_resize(self) -> None:
        """Keep an attached edge fixed when the pet window dimensions change."""
        if not self._state.is_window_attached or self._last_target_bounds is None:
            return

        position = self._follow_position(self._last_target_bounds)
        self._move_to(position)

    def _find_drag_candidate(self, pet_position: QPoint) -> WindowAttachmentCandidate | None:
        pet_bounds = self._pet_bounds(pet_position)
        blockers: list[WindowBounds] = []
        best: WindowAttachmentCandidate | None = None

        for window in sorted(self._drag_snapshot, key=lambda item: item.top_index):
            if self._is_fully_covered(window.bounds, blockers):
                continue
            if window.is_attachable:
                best = self._better_candidate(best, pet_bounds, window)
            blockers.append(window.bounds)
        return best

    def _better_candidate(
        self,
        current: WindowAttachmentCandidate | None,
        pet: WindowBounds,
        target: ExternalWindow,
    ) -> WindowAttachmentCandidate | None:
        enter_x = max(1, round(pet.width * WindowAttachmentConstants.ENTER_RATIO))
        enter_y = max(1, round(pet.height * WindowAttachmentConstants.ENTER_RATIO))
        candidates: list[WindowAttachmentCandidate] = []

        if self._intervals_overlap(pet.y, pet.bottom, target.bounds.y, target.bounds.bottom):
            candidates.extend(
                (
                    self._candidate(target, DockEdge.LEFT, pet.right - target.bounds.x, enter_x),
                    self._candidate(target, DockEdge.RIGHT, target.bounds.right - pet.x, enter_x),
                )
            )
        if self._intervals_overlap(pet.x, pet.right, target.bounds.x, target.bounds.right):
            candidates.extend(
                (
                    self._candidate(target, DockEdge.TOP, pet.bottom - target.bounds.y, enter_y),
                    self._candidate(target, DockEdge.BOTTOM, target.bounds.bottom - pet.y, enter_y),
                )
            )

        for candidate in candidates:
            if candidate is not None and (
                current is None or candidate.enter_depth < current.enter_depth
            ):
                current = candidate
        return current

    @staticmethod
    def _candidate(
        target: ExternalWindow,
        target_edge: DockEdge,
        enter_depth: int,
        enter_range: int,
    ) -> WindowAttachmentCandidate | None:
        if not 0 <= enter_depth <= enter_range:
            return None
        return WindowAttachmentCandidate(
            target,
            target_edge,
            _opposite_edge(target_edge),
            enter_depth,
        )

    def _latched_drag_candidate(
        self,
        pet_position: QPoint,
    ) -> WindowAttachmentCandidate | None:
        if self._latched_candidate is None or self._latch_frames_remaining <= 0:
            return None
        if self._is_dragging_away_from_start(self._latched_candidate):
            self._latched_candidate = None
            self._latch_frames_remaining = 0
            return None
        if not self._is_latch_position(self._latched_candidate, pet_position):
            self._latched_candidate = None
            self._latch_frames_remaining = 0
            return None
        self._latch_frames_remaining -= 1
        return self._latched_candidate

    def _is_dragging_away_from_start(self, candidate: WindowAttachmentCandidate) -> bool:
        """Allow a drag that began attached to leave its original target immediately."""
        return self._drag_started_attachment == (
            candidate.window.window_id,
            candidate.target_edge,
        )

    def _is_latch_position(
        self,
        candidate: WindowAttachmentCandidate,
        pet_position: QPoint,
    ) -> bool:
        """Keep only a brief outer-edge hysteresis; never trap drags inside a target."""
        pet = self._pet_bounds(pet_position)
        target = candidate.window.bounds
        edge = candidate.target_edge
        if edge is DockEdge.LEFT:
            gap = target.x - pet.right
            overlaps = self._intervals_overlap(pet.y, pet.bottom, target.y, target.bottom)
            limit = round(pet.width * WindowAttachmentConstants.DRAG_LATCH_OUTER_RATIO)
        elif edge is DockEdge.RIGHT:
            gap = pet.x - target.right
            overlaps = self._intervals_overlap(pet.y, pet.bottom, target.y, target.bottom)
            limit = round(pet.width * WindowAttachmentConstants.DRAG_LATCH_OUTER_RATIO)
        elif edge is DockEdge.TOP:
            gap = target.y - pet.bottom
            overlaps = self._intervals_overlap(pet.x, pet.right, target.x, target.right)
            limit = round(pet.height * WindowAttachmentConstants.DRAG_LATCH_OUTER_RATIO)
        else:
            gap = pet.y - target.bottom
            overlaps = self._intervals_overlap(pet.x, pet.right, target.x, target.right)
            limit = round(pet.height * WindowAttachmentConstants.DRAG_LATCH_OUTER_RATIO)
        return overlaps and 0 < gap <= max(1, limit)

    def _attach(self, candidate: WindowAttachmentCandidate, pet_position: QPoint) -> None:
        self._state.attach_to_window(
            candidate.presentation_edge,
            candidate.window.window_id,
            candidate.target_edge,
            self._anchor_ratio(
                candidate.window.bounds,
                pet_position,
                candidate.target_edge,
            ),
        )
        self._latched_candidate = candidate
        self._latch_frames_remaining = WindowAttachmentConstants.DRAG_LATCH_FRAMES
        self._next_occlusion_query_at = 0.0
        self._unavailable_polls = 0
        self._last_target_bounds = candidate.window.bounds
        self._native_window.set_active(True)
        self._native_window.restore_window_level()
        self._show()

    def _detach(self) -> None:
        was_attached = self._state.is_window_attached
        self._state.reset()
        self._release_window_attachment()
        if was_attached:
            self._unsnap_until = self._clock() + WindowAttachmentConstants.UNSNAP_COOLDOWN_SECONDS
        self._show()

    def _release_window_attachment(self) -> None:
        """Release native attachment resources while preserving a screen-dock result."""
        self._unavailable_polls = 0
        self._next_occlusion_query_at = 0.0
        self._last_target_bounds = None
        self._native_window.set_active(False)
        self._native_window.restore_window_level()
        self._show()

    def _handle_temporarily_unavailable(self) -> None:
        self._unavailable_polls += 1
        if self._unavailable_polls >= WindowAttachmentConstants.HIDE_CONFIRMATION_POLLS:
            self._hide()

    def _update_target_occlusion(self, target: ExternalWindow, now: float) -> None:
        if now < self._next_occlusion_query_at:
            return
        self._next_occlusion_query_at = (
            now + WindowAttachmentConstants.OCCLUSION_QUERY_INTERVAL_SECONDS
        )

        windows = self._query_service.list_windows()
        stacked_target = next(
            (window for window in windows if window.window_id == target.window_id),
            None,
        )
        if stacked_target is None:
            return

        front_windows = [
            window for window in windows if window.top_index < stacked_target.top_index
        ]
        target_is_behind_front_window = bool(front_windows)
        self._native_window.set_target_occluded(
            stacked_target.window_id,
            target_is_behind_front_window,
        )

    def _follow_position(self, target: WindowBounds) -> QPoint:
        size = self._get_window_size()
        edge = self._state.target_window_edge
        ratio = self._state.anchor_ratio
        if edge is DockEdge.LEFT:
            return QPoint(
                target.x - size.width(),
                self._inside_axis(target.y, target.height, size.height(), ratio),
            )
        if edge is DockEdge.RIGHT:
            return QPoint(
                target.right, self._inside_axis(target.y, target.height, size.height(), ratio)
            )
        if edge is DockEdge.TOP:
            return QPoint(
                self._inside_axis(target.x, target.width, size.width(), ratio),
                target.y - size.height(),
            )
        if edge is DockEdge.BOTTOM:
            return QPoint(
                self._inside_axis(target.x, target.width, size.width(), ratio), target.bottom
            )
        return self._last_applied_position or QPoint()

    def _anchor_ratio(
        self,
        target: WindowBounds,
        pet_position: QPoint,
        target_edge: DockEdge,
    ) -> float:
        size = self._get_window_size()
        if target_edge in (DockEdge.LEFT, DockEdge.RIGHT):
            return self._axis_ratio(pet_position.y(), target.y, target.height, size.height())
        return self._axis_ratio(pet_position.x(), target.x, target.width, size.width())

    @staticmethod
    def _axis_ratio(position: int, start: int, container_size: int, item_size: int) -> float:
        travel = container_size - item_size
        if travel <= 0:
            return DockConstants.DEFAULT_ANCHOR_RATIO
        return max(0.0, min(1.0, (position - start) / travel))

    @staticmethod
    def _inside_axis(start: int, container_size: int, item_size: int, ratio: float) -> int:
        travel = container_size - item_size
        if travel <= 0:
            return round(start + travel / 2)
        return round(start + travel * max(0.0, min(1.0, ratio)))

    def _pet_bounds(self, position: QPoint) -> WindowBounds:
        size = self._get_window_size()
        return WindowBounds(position.x(), position.y(), size.width(), size.height())

    def _move_to(self, position: QPoint) -> None:
        if self._last_applied_position == position:
            return
        self._move_window(position)
        self._last_applied_position = QPoint(position)

    def _hide(self) -> None:
        if self._hidden:
            return
        self._hidden = True
        self._native_window.restore_window_level()
        self._set_hidden(True)

    def _show(self) -> None:
        if not self._hidden:
            return
        self._hidden = False
        self._set_hidden(False)

    @staticmethod
    def _intervals_overlap(
        first_start: int, first_end: int, second_start: int, second_end: int
    ) -> bool:
        return max(first_start, second_start) <= min(first_end, second_end)

    @classmethod
    def _is_fully_covered(cls, rect: WindowBounds, blockers: list[WindowBounds]) -> bool:
        visible = [rect]
        for blocker in blockers:
            visible = [
                fragment for current in visible for fragment in cls._subtract(current, blocker)
            ]
            if not visible:
                return True
        return False

    @staticmethod
    def _subtract(rect: WindowBounds, blocker: WindowBounds) -> list[WindowBounds]:
        left = max(rect.x, blocker.x)
        top = max(rect.y, blocker.y)
        right = min(rect.right, blocker.right)
        bottom = min(rect.bottom, blocker.bottom)
        if right <= left or bottom <= top:
            return [rect]

        fragments: list[WindowBounds] = []
        if rect.y < top:
            fragments.append(WindowBounds(rect.x, rect.y, rect.width, top - rect.y))
        if bottom < rect.bottom:
            fragments.append(WindowBounds(rect.x, bottom, rect.width, rect.bottom - bottom))
        if rect.x < left:
            fragments.append(WindowBounds(rect.x, top, left - rect.x, bottom - top))
        if right < rect.right:
            fragments.append(WindowBounds(right, top, rect.right - right, bottom - top))
        return fragments


def _opposite_edge(edge: DockEdge) -> DockEdge:
    return {
        DockEdge.LEFT: DockEdge.RIGHT,
        DockEdge.RIGHT: DockEdge.LEFT,
        DockEdge.TOP: DockEdge.BOTTOM,
        DockEdge.BOTTOM: DockEdge.TOP,
    }[edge]
