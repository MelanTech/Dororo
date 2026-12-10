"""Shared protocol for independently scheduled pet behaviors."""

from __future__ import annotations

from typing import Protocol


class Behavior(Protocol):
    """An independently configurable runtime behavior."""

    enabled: bool

    def update(self) -> None:
        """Advance behavior state by one runtime tick."""
