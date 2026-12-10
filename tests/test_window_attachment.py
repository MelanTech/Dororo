"""Focused tests for external-window attachment state transitions."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, QRect, QSize

from dororo.behavior.dock.dock_presentation import DockPresentationBehavior
from dororo.behavior.dock.screen_edge_dock import ScreenEdgeDockBehavior
from dororo.behavior.dock.state import DockEdge, DockState
from dororo.behavior.dock.window_attachment import (
    WindowAttachmentBehavior,
    WindowAttachmentCandidate,
)
from dororo.platform.window_query import ExternalWindow, WindowBounds


def make_window(
    window_id: int,
    bounds: WindowBounds,
    top_index: int,
    *,
    minimized: bool = False,
) -> ExternalWindow:
    return ExternalWindow(
        window_id=window_id,
        process_id=window_id,
        title="",
        owner="",
        bounds=bounds,
        minimized=minimized,
        maximized=False,
        fullscreen=False,
        top_index=top_index,
    )


class FakeQueryService:
    def __init__(self, windows: list[ExternalWindow]) -> None:
        self.windows = windows
        self.closed_ids: set[int] = set()

    def list_windows(self) -> list[ExternalWindow]:
        return list(self.windows)

    def get_window(self, window_id: int) -> ExternalWindow | None:
        return next(
            (
                window
                for window in self.windows
                if window.window_id == window_id and window.is_attachable
            ),
            None,
        )

    def window_exists(self, window_id: int) -> bool:
        return window_id not in self.closed_ids


class FakeNativeWindow:
    def __init__(self) -> None:
        self.active: list[bool] = []
        self.occlusion_updates: list[tuple[int, bool]] = []
        self.restore_count = 0
        self.space_changed = False

    def set_active(self, active: bool) -> None:
        self.active.append(active)

    def consume_space_change(self) -> bool:
        changed = self.space_changed
        self.space_changed = False
        return changed

    def set_target_occluded(self, target_window_id: int, occluded: bool) -> None:
        self.occlusion_updates.append((target_window_id, occluded))

    def set_always_on_top(self, enabled: bool) -> None:
        del enabled

    def restore_window_level(self) -> None:
        self.restore_count += 1


class FakeModel:
    def set_offset(self, x: float, y: float) -> None:
        self.offset = (x, y)

    def set_rotation(self, degrees: float) -> None:
        self.rotation = degrees

    def set_part_opacity(self, part_id: str, opacity: float) -> None:
        self.part_opacity = (part_id, opacity)


class WindowAttachmentBehaviorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 0.0
        self.state = DockState()
        self.size = QSize(100, 100)
        self.moves: list[QPoint] = []
        self.hidden: list[bool] = []
        self.native = FakeNativeWindow()
        target = make_window(10, WindowBounds(100, 100, 400, 400), 1)
        self.query = FakeQueryService([target])
        screen_dock = ScreenEdgeDockBehavior(lambda: self.size, self.state)
        self.behavior = WindowAttachmentBehavior(
            self.state,
            screen_dock,
            self.query,
            lambda: self.size,
            self.moves.append,
            self.hidden.append,
            self.native,
            lambda: self.now,
        )
        self.state.attach_to_window(DockEdge.RIGHT, 10, DockEdge.LEFT, 0.5)

    def test_occluded_target_sinks_pet_to_target_layer(self) -> None:
        self.query.windows.insert(0, make_window(20, WindowBounds(100, 100, 400, 400), 0))

        self.behavior.update(is_dragging=False)

        self.assertEqual(self.native.occlusion_updates, [(10, True)])
        self.assertEqual(self.moves, [QPoint(0, 250)])

    def test_front_window_sinks_pet_without_fully_covering_target(self) -> None:
        self.query.windows.insert(0, make_window(20, WindowBounds(100, 100, 40, 40), 0))

        self.behavior.update(is_dragging=False)

        self.assertEqual(self.native.occlusion_updates, [(10, True)])

    def test_space_change_hides_until_target_visibility_is_confirmed(self) -> None:
        self.native.space_changed = True
        self.query.windows = []

        self.behavior.update(is_dragging=False)

        self.assertEqual(self.hidden, [True])
        self.assertGreaterEqual(self.native.restore_count, 1)

    def test_closed_target_detaches_and_restores_native_state(self) -> None:
        self.query.windows = []
        self.query.closed_ids.add(10)

        self.behavior.update(is_dragging=False)

        self.assertFalse(self.state.is_window_attached)
        self.assertEqual(self.native.active, [False])
        self.assertGreaterEqual(self.native.restore_count, 1)

    def test_drag_started_while_attached_does_not_latch_the_same_target(self) -> None:
        self.behavior.begin_drag()
        target = self.query.windows[0]
        candidate = WindowAttachmentCandidate(
            target,
            DockEdge.LEFT,
            DockEdge.RIGHT,
            enter_depth=1,
        )

        self.assertTrue(self.behavior._is_dragging_away_from_start(candidate))

    def test_resize_realigns_left_attachment_without_entering_target(self) -> None:
        self.behavior._last_target_bounds = self.query.windows[0].bounds
        self.size = QSize(200, 100)

        self.behavior.realign_after_resize()

        self.assertEqual(self.moves, [QPoint(-100, 250)])

    def test_resize_realigns_top_attachment_above_target(self) -> None:
        self.state.attach_to_window(DockEdge.BOTTOM, 10, DockEdge.TOP, 0.5)
        self.behavior._last_target_bounds = WindowBounds(100, 200, 400, 400)
        self.size = QSize(100, 250)

        self.behavior.realign_after_resize()

        self.assertEqual(self.moves, [QPoint(250, -50)])

    def test_resize_realigns_screen_top_edge_without_centering_drift(self) -> None:
        self.state.attach_to_screen(DockEdge.TOP)
        screen_dock = ScreenEdgeDockBehavior(lambda: QSize(250, 300), self.state)

        position = screen_dock.realign_after_resize(
            QPoint(520, 180),
            QRect(100, 180, 1200, 800),
        )

        self.assertEqual(position, QPoint(520, 180))

    def test_resize_realigns_screen_right_edge_with_new_width(self) -> None:
        self.state.attach_to_screen(DockEdge.RIGHT)
        screen_dock = ScreenEdgeDockBehavior(lambda: QSize(250, 160), self.state)

        position = screen_dock.realign_after_resize(
            QPoint(900, 420),
            QRect(100, 180, 1200, 800),
        )

        self.assertEqual(position, QPoint(1050, 420))

    def test_follow_motion_applies_target_position_immediately(self) -> None:
        self.behavior.update(is_dragging=False)
        self.query.windows = [make_window(10, WindowBounds(200, 100, 400, 400), 1)]
        self.behavior.update(is_dragging=False)

        self.assertEqual(self.moves[-1], QPoint(100, 250))

    def test_dock_pop_retracts_when_cursor_leaves_model(self) -> None:
        self.state.attach_to_screen(DockEdge.TOP)
        presentation = DockPresentationBehavior(FakeModel(), self.state, 0.14)

        presentation.update(False, model_hovered=True)
        self.assertTrue(presentation.is_popped)

        presentation.update(False, model_hovered=False)
        self.assertFalse(presentation.is_popped)


if __name__ == "__main__":
    unittest.main()
