"""Shared runtime state for the desktop pet."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PetState:
    """Small cross-behavior state surface without Qt or Live2D dependencies."""

    gaze_x: float = 0.0
    gaze_y: float = 0.0
    input_passthrough_enabled: bool = True
    input_is_transparent: bool = False
