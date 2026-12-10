"""Lifecycle management for windows displayed around the desktop pet."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtWidgets import QWidget

from dororo.platform.facade import WindowPlatform
from dororo.settings.controller import SettingsController
from dororo.ui.chat_bubble import ChatBubbleWindow
from dororo.ui.settings.window import SettingsWindow


class AuxiliaryWindowManager(QObject):
    """Own the chat bubble and lazily-created settings window."""

    settings_visibility_changed = Signal(bool)

    def __init__(
        self,
        settings: SettingsController,
        pet_geometry: Callable[[], QRect],
        dock_edge: Callable[[], str | None],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._pet_geometry = pet_geometry
        self._dock_edge = dock_edge
        self._settings_window: SettingsWindow | None = None
        self.chat_bubble = ChatBubbleWindow()

    @property
    def settings_window(self) -> SettingsWindow | None:
        return self._settings_window

    def toggle_settings(self) -> None:
        if self._settings_window is None:
            self._settings_window = SettingsWindow(
                self._settings,
                self.parent(),
            )
            self._settings_window.visibility_changed.connect(self.settings_visibility_changed)
        if self._settings_window.isVisible():
            self._settings_window.hide()
            return
        self._settings_window.show_and_activate()

    def show_pending(self, _message: str = "") -> None:
        self.chat_bubble.show_pending(self._pet_geometry(), self._dock_edge())

    def append_delta(self, text: str) -> None:
        self.chat_bubble.append_delta(text)

    def finish_response(self, text: str) -> None:
        self.chat_bubble.finish(text)

    def show_error(self, message: str) -> None:
        self.chat_bubble.show_error(
            message,
            self._pet_geometry(),
            self._dock_edge(),
        )

    def show_context_cleared(self) -> None:
        self.chat_bubble.show_context_cleared(
            self._pet_geometry(),
            self._dock_edge(),
        )

    def position_chat_bubble(self) -> None:
        if self.chat_bubble.isVisible():
            self.chat_bubble.position_near_pet(
                self._pet_geometry(),
                self._dock_edge(),
            )

    def hide_chat_bubble(self) -> None:
        self.chat_bubble.hide()

    def set_always_on_top(
        self,
        platform: WindowPlatform,
        enabled: bool,
    ) -> None:
        self.chat_bubble.set_always_on_top(enabled)
        platform.set_auxiliary_always_on_top(self.chat_bubble, True)

    def apply_theme(self, theme: str) -> None:
        self.chat_bubble.apply_theme(theme)

    def set_random_wander_enabled(self, enabled: bool) -> None:
        if self._settings_window is not None:
            self._settings_window.set_random_wander_enabled(enabled)

    def set_full_input_passthrough_enabled(self, enabled: bool) -> None:
        if self._settings_window is not None:
            self._settings_window.set_full_input_passthrough_enabled(enabled)

    def set_pet_opacity(self, percent: int) -> None:
        if self._settings_window is not None:
            self._settings_window.set_pet_opacity(percent)

    def close_all(self) -> None:
        self.chat_bubble.close()
        if self._settings_window is not None:
            self._settings_window.close()
