"""Fullscreen-aware desktop-pet visibility policy."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer

from dororo.core.constants import WindowConstants


class FullscreenVisibilityController(QObject):
    """Hide and restore the pet when an external app enters fullscreen."""

    def __init__(
        self,
        *,
        can_manage: Callable[[], bool],
        enabled: Callable[[], bool],
        fullscreen_active: Callable[[], bool],
        pet_visible: Callable[[], bool],
        show_pet: Callable[[], None],
        hide_pet: Callable[[], None],
        before_hide: Callable[[], None],
        parent: QObject,
    ) -> None:
        super().__init__(parent)
        self._can_manage = can_manage
        self._enabled = enabled
        self._fullscreen_active = fullscreen_active
        self._pet_visible = pet_visible
        self._show_pet = show_pet
        self._hide_pet = hide_pet
        self._before_hide = before_hide
        self._auto_hidden = False

        self._timer = QTimer(self)
        self._timer.setInterval(WindowConstants.FULLSCREEN_POLL_INTERVAL_MS)
        self._timer.timeout.connect(self.poll)
        self._timer.start()

    def reset(self) -> None:
        """Forget an automatic hide after an explicit user visibility request."""
        self._auto_hidden = False

    def stop(self) -> None:
        """Stop polling during application shutdown."""
        self._timer.stop()

    def poll(self) -> None:
        if not self._can_manage():
            return
        if not self._enabled():
            if self._auto_hidden:
                self._auto_hidden = False
                self._show_pet()
            return

        if self._fullscreen_active():
            if self._pet_visible():
                self._auto_hidden = True
                self._before_hide()
                self._hide_pet()
            return

        if self._auto_hidden:
            self._auto_hidden = False
            self._show_pet()
