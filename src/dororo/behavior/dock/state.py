"""Shared state for screen-edge docking behaviors."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from dororo.behavior.constants import DockConstants


class DockEdge(str, Enum):
    """The screen edge currently selected for docking."""

    NONE = "none"
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"


class DockTarget(str, Enum):
    """The surface to which the pet window is currently attached."""

    NONE = "none"
    SCREEN = "screen"
    WINDOW = "window"


@dataclass
class DockState:
    """Current dock selection shared by position and presentation behaviors."""

    edge: DockEdge = DockEdge.NONE
    target: DockTarget = DockTarget.NONE
    target_window_id: int | None = None
    target_window_edge: DockEdge = DockEdge.NONE
    anchor_ratio: float = DockConstants.DEFAULT_ANCHOR_RATIO

    @property
    def is_docked(self) -> bool:
        """Whether the pet is attached to any screen edge."""
        return self.edge is not DockEdge.NONE

    @property
    def is_window_attached(self) -> bool:
        """Whether the pet follows an external application window."""
        return self.target is DockTarget.WINDOW and self.target_window_id is not None

    def attach_to_screen(self, edge: DockEdge) -> None:
        """Set a screen-edge attachment or clear docking for ``NONE``."""
        if edge is DockEdge.NONE:
            self.reset()
            return
        self.edge = edge
        self.target = DockTarget.SCREEN
        self.target_window_id = None
        self.target_window_edge = edge
        self.anchor_ratio = DockConstants.DEFAULT_ANCHOR_RATIO

    def attach_to_window(
        self,
        presentation_edge: DockEdge,
        window_id: int,
        window_edge: DockEdge,
        anchor_ratio: float,
    ) -> None:
        """Attach the pet to one edge of an external application window."""
        self.edge = presentation_edge
        self.target = DockTarget.WINDOW
        self.target_window_id = window_id
        self.target_window_edge = window_edge
        self.anchor_ratio = max(0.0, min(1.0, anchor_ratio))

    def reset(self) -> None:
        """Clear the current dock selection."""
        self.edge = DockEdge.NONE
        self.target = DockTarget.NONE
        self.target_window_id = None
        self.target_window_edge = DockEdge.NONE
        self.anchor_ratio = DockConstants.DEFAULT_ANCHOR_RATIO
