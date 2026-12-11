"""System-tray UI and action state."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from dororo.i18n import t
from dororo.platform.tray_icon import create_tray_icon


class TrayController(QObject):
    """Own the system tray while exposing application-level intent as signals."""

    pet_visibility_requested = Signal(bool)
    toolbar_toggled = Signal(bool)
    full_input_passthrough_toggled = Signal(bool)
    settings_requested = Signal()
    quit_requested = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._tray = QSystemTrayIcon(parent)
        self._tray.setIcon(create_tray_icon())
        self._tray.setToolTip("Dororo")

        menu = QMenu(parent)
        self._show_pet_action = QAction(parent)
        self._show_pet_action.setCheckable(True)
        self._show_pet_action.triggered.connect(self.pet_visibility_requested)
        self._toolbar_action = QAction(parent)
        self._toolbar_action.setCheckable(True)
        self._toolbar_action.toggled.connect(self.toolbar_toggled)
        self._full_input_passthrough_action = QAction(parent)
        self._full_input_passthrough_action.setCheckable(True)
        self._full_input_passthrough_action.toggled.connect(self.full_input_passthrough_toggled)
        self._settings_action = QAction(parent)
        self._settings_action.triggered.connect(self.settings_requested)
        self._quit_action = QAction(parent)
        self._quit_action.triggered.connect(self.quit_requested)

        menu.addAction(self._show_pet_action)
        menu.addAction(self._toolbar_action)
        menu.addAction(self._full_input_passthrough_action)
        menu.addAction(self._settings_action)
        menu.addSeparator()
        menu.addAction(self._quit_action)
        self._tray.setContextMenu(menu)
        self.retranslate_ui()

    @property
    def is_visible(self) -> bool:
        return self._tray.isVisible()

    def show(self) -> None:
        self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def set_pet_checked(self, checked: bool) -> None:
        self._show_pet_action.setChecked(checked)

    def set_toolbar_checked(self, checked: bool) -> None:
        self._set_checked(self._toolbar_action, checked)

    def set_toolbar_enabled(self, enabled: bool) -> None:
        self._toolbar_action.setEnabled(enabled)

    def set_full_input_passthrough_checked(self, checked: bool) -> None:
        self._set_checked(self._full_input_passthrough_action, checked)

    def retranslate_ui(self) -> None:
        self._show_pet_action.setText(t("tray.show_pet"))
        self._toolbar_action.setText(t("tray.show_toolbar"))
        self._full_input_passthrough_action.setText(t("tray.full_input_passthrough"))
        self._settings_action.setText(t("toolbar.settings"))
        self._quit_action.setText(t("tray.quit"))

    @staticmethod
    def _set_checked(action: QAction, checked: bool) -> None:
        if action.isChecked() == checked:
            return
        action.blockSignals(True)
        action.setChecked(checked)
        action.blockSignals(False)
