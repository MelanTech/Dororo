"""Main transparent desktop-pet window and its local interaction controls."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import (
    QCloseEvent,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QGuiApplication,
    QHideEvent,
    QMoveEvent,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMessageBox,
    QStackedLayout,
    QWidget,
)

from dororo.chat.runtime import ChatRuntime
from dororo.core.constants import WindowConstants
from dororo.i18n import t
from dororo.platform.facade import WindowPlatform
from dororo.platform.tray_icon import create_application_icon
from dororo.render.model_paths import discover_models, find_default_model, model_id, startup_model
from dororo.runtime.pet_runtime import PetRuntime
from dororo.settings.controller import SettingsController
from dororo.ui.auxiliary_windows import AuxiliaryWindowManager
from dororo.ui.constants import ToolbarConstants
from dororo.ui.dynamic_island import DynamicIsland
from dororo.ui.file_feeding import dropped_file_paths, trash_dropped_paths
from dororo.ui.fullscreen_visibility import FullscreenVisibilityController
from dororo.ui.pet_canvas import PetCanvas
from dororo.ui.styles import load_stylesheet
from dororo.ui.toolbar import PetToolbar
from dororo.ui.tray import TrayController

logger = logging.getLogger(__name__)


class MainWindow(QWidget):
    """Own the transparent pet window, tray controls, and window-scale behavior."""

    def __init__(self, settings: SettingsController) -> None:
        super().__init__()
        self._settings = settings
        self._is_quitting = False
        self._file_feed_pending = False
        self._file_feed_generation = 0
        self._file_drag_generation: int | None = None
        self._full_input_passthrough_enabled = settings.settings.window.full_input_passthrough
        self._show_on_all_spaces_enabled = settings.settings.window.show_on_all_spaces
        self._pet_opacity = settings.settings.window.opacity_percent / 100.0
        self._window_attachment_hidden = False
        self._toolbar_visible = False
        self._model_load_error: str | None = None
        self._island_preview_origin: QPoint | None = None
        self._minimum_size = WindowConstants.MINIMUM_SIZE
        self._maximum_size = WindowConstants.MAXIMUM_SIZE

        self.setWindowTitle("Dororo")
        self.setWindowIcon(create_application_icon())
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        if settings.settings.window.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setObjectName("petWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(load_stylesheet("main_window.qss"))
        initial_size = self._size_for_scale(settings.settings.window.scale_percent)
        self.resize(initial_size, initial_size)
        last_position = settings.settings.window.point()
        if last_position is not None and settings.settings.window.remember_window_state:
            self.move(last_position)
        self.setWindowOpacity(self._pet_opacity)

        self._platform = WindowPlatform(self)
        self._window_query_service = self._platform.window_query
        self._window_attachment_native = self._platform.window_attachment
        startup_path, self._startup_skin_missing = startup_model(settings.settings.skin_id)
        self._runtime = PetRuntime(
            startup_path,
            self.pos,
            self.size,
            self._move_pet_window,
            self.resize_by_wheel,
            self._set_native_input_transparent,
            self._window_query_service,
            self._window_attachment_native,
            self._set_window_attachment_hidden,
            self._available_screen_geometry,
        )
        self._canvas = PetCanvas(self._runtime, self)
        self._island = DynamicIsland() if sys.platform == "darwin" else None
        if self._island is not None:
            self._island.screen_width_changed.connect(settings.set_island_screen_width)
            settings.set_island_screen_width(self._island.screen_width)
            self._island.set_collapsed_width(settings.settings.window.island_width_pt)
            self._island.set_expanded_width(settings.settings.window.island_expanded_width_pt)
            self._settings.island_width_changed.connect(self._island.set_collapsed_width)
            self._settings.island_expanded_width_changed.connect(self._island.set_expanded_width)
            self._settings.island_enabled_changed.connect(self._set_island_enabled)
            self._island.avatar_released.connect(self._release_from_island)
            self._island.avatar_preview_moved.connect(self._preview_from_island)
            self._island.avatar_preview_ended.connect(self._restore_island_preview)
            self._canvas.window_drag_released.connect(self._return_to_island)
        self._toolbar = PetToolbar(self)
        self._toolbar.setVisible(False)
        self._auxiliary = AuxiliaryWindowManager(
            self._settings,
            self._pet_geometry,
            self._chat_bubble_dock_edge,
            self,
        )
        self._chat_runtime = ChatRuntime(self._settings, self)
        self._runtime.set_ui_hit_test(self._is_toolbar_hit)
        self._status = QLabel(t("app.loading_model"), self)
        self._status.setObjectName("modelStatus")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status.setWordWrap(True)
        self._feed_status = QLabel(self)
        self._feed_status.setObjectName("feedStatus")
        self._feed_status.setTextFormat(Qt.TextFormat.PlainText)
        self._feed_status.setWordWrap(True)
        self._feed_status.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._feed_status.hide()
        self._feed_status_timer = QTimer(self)
        self._feed_status_timer.setSingleShot(True)
        self._feed_status_timer.timeout.connect(self._feed_status.hide)

        layout = QStackedLayout(self)
        layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._canvas)
        layout.addWidget(self._status)

        self._canvas.model_loaded.connect(self._on_model_loaded)
        self._canvas.initialization_failed.connect(self._on_model_load_failed)
        self._canvas.startup_skin_failed.connect(self._on_startup_skin_failed)
        self._canvas.docking_changed.connect(self._on_docking_changed)
        self._canvas.toolbar_toggle_requested.connect(self.toggle_toolbar)
        self._toolbar.always_on_top_changed.connect(self._settings.set_always_on_top)
        self._toolbar.stroll_changed.connect(self._settings.set_random_wander)
        self._toolbar.mouse_follow_changed.connect(self._settings.set_mouse_follow)
        self._toolbar.chat_send_requested.connect(self._chat_runtime.send_message)
        self._toolbar.chat_clear_context_requested.connect(self._chat_runtime.clear_context)
        self._toolbar.settings_requested.connect(self._auxiliary.toggle_settings)
        self._toolbar.exit_requested.connect(self._quit_application)
        self._chat_runtime.response_started.connect(self._auxiliary.show_pending)
        self._chat_runtime.response_delta.connect(self._auxiliary.append_delta)
        self._chat_runtime.response_finished.connect(self._auxiliary.finish_response)
        self._chat_runtime.error_received.connect(self._auxiliary.show_error)
        self._chat_runtime.context_cleared.connect(self._auxiliary.show_context_cleared)
        self._auxiliary.settings_visibility_changed.connect(self._toolbar.set_settings_open)
        self._tray = TrayController(self)
        self._tray.pet_visibility_requested.connect(self._set_pet_visible)
        self._tray.toolbar_toggled.connect(self.set_toolbar_visible)
        self._tray.full_input_passthrough_toggled.connect(self._settings.set_full_input_passthrough)
        self._tray.settings_requested.connect(self._auxiliary.toggle_settings)
        self._tray.quit_requested.connect(self._quit_application)
        self._tray.show()
        self._fullscreen_visibility = FullscreenVisibilityController(
            can_manage=lambda: not self._is_quitting,
            enabled=lambda: self._settings.settings.window.auto_hide_fullscreen,
            fullscreen_active=self._platform.has_fullscreen_external_window,
            pet_visible=self.isVisible,
            show_pet=self.show,
            hide_pet=self.hide,
            before_hide=lambda: self.set_toolbar_visible(False),
            parent=self,
        )
        self._connect_settings_controller()
        self._apply_initial_settings()
        self.setAcceptDrops(True)
        application = QApplication.instance()
        if application is not None:
            application.aboutToQuit.connect(self._close_auxiliary_windows)

    def show_initial_surface(self) -> None:
        """Start with the docked avatar on macOS and the pet on other platforms."""
        if self._island is None or not self._settings.settings.window.island_enabled:
            self._set_pet_visible(True)
        else:
            self._island.show()
        if self._startup_skin_missing:
            self._startup_skin_missing = False
            self._show_startup_skin_warning(t("app.skin_missing"))

    def _on_startup_skin_failed(self, detail: str, fallback_loaded: bool) -> None:
        if not self._settings.settings.skin_id:
            return
        if fallback_loaded:
            message = t("app.skin_fallback")
        else:
            message = t("app.skin_load_failed")
        # Let Qt finish initializing the canvas before opening a top-level window.
        QTimer.singleShot(0, self, lambda: self._show_startup_skin_warning(message, detail))

    def _show_startup_skin_warning(self, message: str, detail: str = "") -> None:
        parent = self._island if not self.isVisible() and self._island is not None else self
        dialog = QMessageBox(QMessageBox.Icon.Warning, "Dororo", message, parent=parent)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if detail:
            dialog.setDetailedText(detail)
        dialog.show()

    def _set_island_enabled(self, enabled: bool) -> None:
        island = self._island
        if island is None or island.isVisible() == enabled:
            return
        self._canvas.cancel_window_drag()
        if enabled:
            island.show()
            return

        pet_in_island = island.avatar_visible
        island.hide()
        if pet_in_island:
            # Hiding the island cancels any preview and restores the last desktop position.
            self._runtime.window_attachment.reset()
            area = self._available_screen_geometry(self.pos(), self.size())
            if area is not None:
                self._move_pet_to_work_area(self.pos(), area)
            self._set_pet_visible(True)

    def _move_pet_to_work_area(self, position: QPoint, area: QRect) -> None:
        x = max(area.left(), min(position.x(), area.right() - self.width() + 1))
        y = max(area.top(), min(position.y(), area.bottom() - self.height() + 1))
        self._move_pet_window(QPoint(x, y))

    def _release_from_island(self, position: QPoint) -> None:
        screen = QGuiApplication.screenAt(position)
        if screen is None or (self.isVisible() and self._island_preview_origin is None):
            return
        area = screen.availableGeometry()
        if not area.contains(position):
            return

        if self._island_preview_origin is None:
            self._runtime.window_attachment.reset()
        # Center the pet on the pointer, keeping as much of it on-screen as possible.
        self._move_pet_to_work_area(position - QPoint(self.width() // 2, self.height() // 2), area)
        self._island_preview_origin = None
        self._runtime.placement_preview = False
        self._settings.set_last_position(self.pos())
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self._set_pet_visible(True)
        if self._island is not None:
            self._island.set_avatar_visible(False)

    def _preview_from_island(self, position: QPoint) -> None:
        first_move = self._island_preview_origin is None
        if first_move:
            if self.isVisible():
                return
            self._island_preview_origin = self.pos()
            self._runtime.placement_preview = True
            self._runtime.window_attachment.reset()
        self._move_pet_window(position - QPoint(self.width() // 2, self.height() // 2))
        if first_move:
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self.show()

    def _restore_island_preview(self) -> None:
        if self._island_preview_origin is not None:
            self.hide()
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
            self._move_pet_window(self._island_preview_origin)
            self._island_preview_origin = None
            self._runtime.placement_preview = False

    def _return_to_island(self, position: QPoint) -> None:
        if (
            self._island is None
            or not self._island.isVisible()
            or not self.isVisible()
            or not self._island.geometry().contains(position)
        ):
            return
        self.set_toolbar_visible(False)
        self._set_pet_visible(False)
        self._island.set_avatar_visible(True)

    def resize_by_wheel(self, steps: float) -> None:
        """Scale the window around its center in bounded, proportional steps."""
        factor = WindowConstants.SCALE_STEP ** max(
            -WindowConstants.MAX_WHEEL_STEPS,
            min(WindowConstants.MAX_WHEEL_STEPS, steps),
        )
        old_size = self.size()
        width = max(self._minimum_size, min(self._maximum_size, round(old_size.width() * factor)))
        height = max(self._minimum_size, min(self._maximum_size, round(old_size.height() * factor)))
        new_size = old_size.expandedTo(old_size)
        new_size.setWidth(width)
        new_size.setHeight(height)
        if new_size == old_size:
            return

        old_position = self.pos()
        is_window_attached = self._runtime.window_attachment.is_attached
        is_screen_docked = self._runtime.is_docked and not is_window_attached
        screen_geometry = (
            self._screen_geometry_for_scope(old_position, old_size) if is_screen_docked else None
        )
        center = self.frameGeometry().center() if not is_window_attached else None
        self.resize(new_size)
        if is_window_attached:
            self._runtime.realign_window_attachment()
            return
        if screen_geometry is not None:
            self._move_pet_window(
                self._runtime.realign_screen_edge_dock(old_position, screen_geometry)
            )
        else:
            self.move(center - QPoint(new_size.width() // 2, new_size.height() // 2))
        self._settings.set_pet_scale(round(new_size.width() / WindowConstants.DEFAULT_SIZE * 100))

    def set_pet_scale_percent(self, percent: int) -> None:
        """Resize the pet to an absolute percentage from settings."""
        percent = max(
            WindowConstants.MIN_SCALE_PERCENT,
            min(WindowConstants.MAX_SCALE_PERCENT, int(percent)),
        )
        old_size = self.size()
        target_size = self._size_for_scale(percent)
        new_size = QSize(target_size, target_size)
        if new_size == old_size:
            return

        old_position = self.pos()
        is_window_attached = self._runtime.window_attachment.is_attached
        is_screen_docked = self._runtime.is_docked and not is_window_attached
        screen_geometry = (
            self._screen_geometry_for_scope(old_position, old_size) if is_screen_docked else None
        )
        center = self.frameGeometry().center() if not is_window_attached else None
        self.resize(new_size)
        if is_window_attached:
            self._runtime.realign_window_attachment()
        elif screen_geometry is not None:
            self._move_pet_window(
                self._runtime.realign_screen_edge_dock(old_position, screen_geometry)
            )
        else:
            self.move(center - QPoint(new_size.width() // 2, new_size.height() // 2))

    def _move_pet_window(self, position: QPoint) -> None:
        """Move the pet, correcting a macOS edge constraint only when necessary."""
        self._platform.move_to(position)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Hide to tray on ordinary close, but close all auxiliary windows on exit."""
        if not self._is_quitting and self._tray.is_visible:
            self._set_pet_visible(False)
            event.ignore()
            return
        self._close_auxiliary_windows()
        event.accept()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep the floating toolbar centered along the pet window bottom edge."""
        super().resizeEvent(event)
        self._position_toolbar()
        if self._feed_status.isVisible():
            self._position_feed_status()
        self._auxiliary.position_chat_bubble()

    def moveEvent(self, event: QMoveEvent) -> None:
        """Remember the final visible position; writes are de-duplicated by the controller."""
        super().moveEvent(event)
        self._auxiliary.position_chat_bubble()
        if (
            hasattr(self, "_runtime")
            and self._island_preview_origin is None
            and not self._runtime.is_docked
        ):
            self._settings.set_last_position(self.pos())

    def showEvent(self, event: QShowEvent) -> None:
        """Enable off-screen placement after Qt has created the native pet window."""
        super().showEvent(event)
        if self._island is not None and self._island_preview_origin is None:
            self._island.set_avatar_visible(False)
        self._platform.allow_offscreen()
        self._platform.set_show_on_all_spaces(
            self._show_on_all_spaces_enabled,
            self,
        )
        self._auxiliary.position_chat_bubble()

    def hideEvent(self, event: QHideEvent) -> None:
        """Keep quick chat UI out of sight whenever the desktop pet is hidden."""
        super().hideEvent(event)
        self._feed_status.hide()
        if hasattr(self, "_auxiliary"):
            self._auxiliary.hide_chat_bubble()

    def _set_pet_visible(self, visible: bool) -> None:
        """Apply a manual visibility request and cancel any pending fullscreen restore."""
        self._fullscreen_visibility.reset()
        self._tray.set_pet_checked(visible)
        if not visible:
            self.hide()
            return
        if not self._full_input_passthrough_enabled:
            self._runtime.force_input_transparent(False)
        self.show()
        self.raise_()

    def toggle_toolbar(self) -> None:
        """Mirror the original middle-click toolbar toggle."""
        if self._runtime.is_docked:
            self.set_toolbar_visible(False)
            return
        self.set_toolbar_visible(not self._toolbar_visible)

    def set_toolbar_visible(self, visible: bool) -> None:
        """Show or hide the toolbar and preserve input access to its buttons."""
        visible = (
            visible and not self._runtime.is_docked and not self._full_input_passthrough_enabled
        )
        self._toolbar_visible = visible
        self._toolbar.setVisible(visible)
        self._tray.set_toolbar_checked(visible)
        self._runtime.set_input_passthrough_enabled(True)
        if visible:
            self._position_toolbar()
            self._toolbar.raise_()
            self._runtime.force_input_transparent(False)

    def _on_docking_changed(self, docked: bool) -> None:
        """Keep the toolbar unavailable while any screen or window attachment is active."""
        self._tray.set_toolbar_enabled(not docked)
        if docked:
            self._toolbar.hide_transient_menu()
            self.set_toolbar_visible(False)
        self._auxiliary.position_chat_bubble()

    def _position_toolbar(self) -> None:
        if not hasattr(self, "_toolbar"):
            return
        scale = max(
            ToolbarConstants.MIN_SCALE,
            min(
                ToolbarConstants.MAX_SCALE,
                self.width() / ToolbarConstants.REFERENCE_WINDOW_WIDTH,
            ),
        )
        available_width = max(
            1,
            self.width() - ToolbarConstants.HORIZONTAL_MARGIN,
        )
        width = min(
            available_width,
            max(
                ToolbarConstants.MIN_WIDTH,
                round(ToolbarConstants.BASE_WIDTH * scale),
            ),
        )
        self._toolbar.set_scale_factor(scale)
        self._toolbar.setFixedWidth(width)
        margin = round(ToolbarConstants.VERTICAL_MARGIN * scale)
        self._toolbar.move(
            (self.width() - width) // 2, self.height() - self._toolbar.height() - margin
        )

    def _is_toolbar_hit(self, local_position: QPoint) -> bool:
        """Keep the floating toolbar interactive without disabling background pass-through."""
        return self._toolbar_visible and self._toolbar.geometry().contains(local_position)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        # Internal island drags use mouse events. File feeding uses local URLs from Qt drops.
        # Qt requires an accepted enter to deliver moves as the cursor crosses the pet.
        # The immediately following move and the final drop each check the actual pixel.
        self._file_drag_generation = None
        if self._can_route_file_drag(event) and dropped_file_paths(event.mimeData()):
            self._file_drag_generation = self._file_feed_generation
            self._accept_file_drop(event)
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._file_drag_generation = None
        super().dragLeaveEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if self._can_feed_at(event) and dropped_file_paths(event.mimeData()):
            self._accept_file_drop(event)
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        generation = self._file_drag_generation
        can_feed = self._can_feed_at(event)
        self._file_drag_generation = None
        if generation is None or not can_feed:
            event.ignore()
            return
        paths = dropped_file_paths(event.mimeData())
        if not paths:
            event.ignore()
            return
        self._file_feed_pending = True
        self._accept_file_drop(event)
        QTimer.singleShot(0, lambda: self._feed_dropped_paths(paths, generation))

    def _can_feed_at(self, event: QDropEvent) -> bool:
        position = event.position().toPoint()
        return (
            self._can_route_file_drag(event)
            and self._file_drag_generation == self._file_feed_generation
            and not self._is_toolbar_hit(position)
            and self._runtime.input_passthrough.is_model_opaque(
                self._canvas.mapFrom(self, position)
            )
        )

    def _can_route_file_drag(self, event: QDropEvent) -> bool:
        return (
            self._can_continue_file_feed(self._file_feed_generation)
            and not self._file_feed_pending
            and self.isVisible()
            and not self._full_input_passthrough_enabled
            and not self._window_attachment_hidden
            and self._pet_opacity > 0
            and bool(event.possibleActions() & Qt.DropAction.CopyAction)
            and self._runtime.is_model_loaded
        )

    @staticmethod
    def _accept_file_drop(event: QDropEvent) -> None:
        # The source must never perform a move after the drag finishes.
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def _on_file_feeding_changed(self, enabled: bool) -> None:
        if not enabled:
            # Invalidate the current drag and any queued drop, even if re-enabled.
            self._file_feed_generation += 1

    def _can_continue_file_feed(self, generation: int) -> bool:
        return (
            not self._is_quitting
            and self._settings.settings.interaction.file_feeding_enabled is True
            and generation == self._file_feed_generation
        )

    def _feed_dropped_paths(self, paths: tuple[Path, ...], generation: int) -> None:
        def can_trash() -> bool:
            return self._can_continue_file_feed(generation)

        try:
            if not can_trash():
                return
            moved, failures = trash_dropped_paths(paths, can_trash=can_trash)
            if failures:
                self._runtime.animation.stop_chew()
                self._show_feed_failure(moved, failures)
            elif moved and can_trash():
                self._feed_status.hide()
                self._runtime.animation.play_chew()
        finally:
            self._file_feed_pending = False

    def _show_feed_failure(self, moved: int, failures: dict[Path, str]) -> None:
        for path, reason in failures.items():
            logger.warning("Could not move dropped item %r to Trash: %s", str(path), reason)
        if not self.isVisible():
            return
        summary = t("feed.result").format(moved=moved, failed=len(failures))
        path, reason = next(iter(failures.items()))
        self._feed_status.setText(f"{summary}\n{path.name or str(path)} · {reason}")
        self._position_feed_status()
        self._feed_status.show()
        self._feed_status.raise_()
        self._feed_status_timer.start(7000)

    def _position_feed_status(self) -> None:
        width = max(1, self.width() - 16)
        height = min(self._feed_status.heightForWidth(width), self.height() - 16)
        self._feed_status.setGeometry(8, 8, width, max(1, height))

    def _set_always_on_top(self, enabled: bool) -> None:
        if not self._platform.set_always_on_top(enabled):
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
            if self.isVisible():
                self.show()
        self._toolbar.set_always_on_top(enabled)
        self._auxiliary.set_always_on_top(self._platform, enabled)

    def _set_show_on_all_spaces(self, enabled: bool) -> None:
        """Toggle whether every Dororo window joins all macOS Spaces."""
        self._show_on_all_spaces_enabled = enabled
        self._platform.set_show_on_all_spaces(
            enabled,
            self,
            self._toolbar,
            self._auxiliary.chat_bubble,
        )
        if self._island is not None:
            self._island.set_show_on_all_spaces(enabled)

    def _set_mouse_follow(self, enabled: bool) -> None:
        self._runtime.set_mouse_follow_enabled(enabled)
        self._toolbar.set_mouse_follow(enabled)

    def _set_random_wander(self, enabled: bool) -> None:
        """Synchronize the idle-wander toggle across every available control."""
        self._runtime.set_random_wander_enabled(enabled)
        self._toolbar.set_stroll(enabled)
        self._auxiliary.set_random_wander_enabled(enabled)

    def _set_full_input_passthrough(self, enabled: bool) -> None:
        """Synchronize complete click-through without disabling alpha pass-through."""
        self._full_input_passthrough_enabled = enabled
        self._tray.set_full_input_passthrough_checked(enabled)
        if enabled:
            self.set_toolbar_visible(False)
        self._runtime.set_full_input_passthrough(enabled)
        self._auxiliary.set_full_input_passthrough_enabled(enabled)

    def _set_pet_opacity(self, percent: int) -> None:
        """Apply a user-selected overall opacity while preserving attachment hiding."""
        self._pet_opacity = max(0.0, min(1.0, percent / 100.0))
        if not self._window_attachment_hidden:
            self.setWindowOpacity(self._pet_opacity)
        self._auxiliary.set_pet_opacity(round(self._pet_opacity * 100))

    def _pet_geometry(self) -> QRect:
        return QRect(self.pos(), self.size())

    def _chat_bubble_dock_edge(self) -> str | None:
        """Return the physical attachment edge that should drive bubble placement."""
        dock_state = self._runtime.dock_state
        if not dock_state.is_docked:
            return None
        if dock_state.is_window_attached:
            return dock_state.target_window_edge.value
        return dock_state.edge.value

    def _quit_application(self) -> None:
        """Treat the desktop-pet window as the application lifetime owner."""
        if self._is_quitting:
            return
        self._is_quitting = True
        self._fullscreen_visibility.stop()
        self._close_auxiliary_windows()
        self._tray.hide()
        self.close()
        QApplication.quit()

    def _close_auxiliary_windows(self) -> None:
        """Close every window owned by the desktop pet before its process exits."""
        self._toolbar.hide_transient_menu()
        if self._island is not None:
            self._island.close()
        if hasattr(self, "_chat_runtime"):
            self._chat_runtime.cancel_current_request()
        if hasattr(self, "_auxiliary"):
            self._auxiliary.close_all()

    def current_skin(self) -> Path | None:
        return self._runtime.model_path if self._runtime.is_model_loaded else None

    def apply_skin(self, path: Path) -> None:
        if path not in discover_models():
            raise ValueError(t("settings.skin.missing"))
        self._canvas.apply_skin(path, lambda: self._settings.save_skin(model_id(path)))

    def _on_model_loaded(self, model_path: str) -> None:
        del model_path
        self._model_load_error = None
        self._status.hide()

    def _on_model_load_failed(self, message: str) -> None:
        self._model_load_error = message
        self._status.setText(self._model_load_error_text())
        self._status.show()

    def _model_load_error_text(self) -> str:
        model_path: Path | None = find_default_model()
        message = self._model_load_error or ""
        if model_path is None:
            message = f"{message}\n\n{t('app.model_directory')}"
        return message

    def _retranslate_ui(self, _language: str | None = None) -> None:
        del _language
        self._status.setText(
            self._model_load_error_text()
            if self._model_load_error is not None
            else t("app.loading_model")
        )
        self._tray.retranslate_ui()
        self._toolbar.retranslate_ui()

    def _set_native_input_transparent(self, enabled: bool) -> bool:
        """Delegate input transparency to the platform layer."""
        return self._platform.set_input_transparent(enabled)

    @staticmethod
    def _available_screen_geometry(position: QPoint, size: QSize) -> QRect | None:
        """Return the current pet screen's work area for idle random movement."""
        center = QPoint(
            position.x() + size.width() // 2,
            position.y() + size.height() // 2,
        )
        screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else None

    def _set_window_attachment_hidden(self, hidden: bool) -> None:
        """Hide an attached pet without changing its position or attachment state."""
        self._window_attachment_hidden = hidden
        self.setWindowOpacity(0.0 if hidden else self._pet_opacity)
        if hidden and hasattr(self, "_auxiliary"):
            self._auxiliary.hide_chat_bubble()

    @staticmethod
    def _size_for_scale(percent: int) -> int:
        return max(
            WindowConstants.MINIMUM_SIZE,
            min(
                WindowConstants.MAXIMUM_SIZE,
                round(WindowConstants.DEFAULT_SIZE * percent / 100),
            ),
        )

    def _connect_settings_controller(self) -> None:
        self._settings.always_on_top_changed.connect(self._set_always_on_top)
        self._settings.show_on_all_spaces_changed.connect(self._set_show_on_all_spaces)
        self._settings.mouse_follow_changed.connect(self._set_mouse_follow)
        self._settings.random_wander_changed.connect(self._set_random_wander)
        self._settings.file_feeding_changed.connect(self._on_file_feeding_changed)
        self._settings.wander_style_changed.connect(self._runtime.set_wander_style)
        self._settings.screen_edge_dock_changed.connect(self._runtime.set_screen_edge_dock_enabled)
        self._settings.window_attachment_changed.connect(
            self._runtime.set_window_attachment_enabled
        )
        self._settings.full_input_passthrough_changed.connect(self._set_full_input_passthrough)
        self._settings.pet_opacity_changed.connect(self._set_pet_opacity)
        self._settings.pet_scale_changed.connect(self.set_pet_scale_percent)
        self._settings.dock_scope_changed.connect(self._runtime.set_dock_scope)
        self._settings.fps_limit_changed.connect(self._canvas.set_fps_limit)
        self._settings.vsync_changed.connect(self._canvas.set_vsync_enabled)
        self._settings.theme_changed.connect(self._auxiliary.apply_theme)
        self._settings.language_changed.connect(self._retranslate_ui)
        self._settings.reset_window_position_requested.connect(self._reset_pet_position)

    def _apply_initial_settings(self) -> None:
        settings = self._settings.settings
        self._runtime.set_mouse_follow_enabled(settings.interaction.mouse_follow)
        self._runtime.set_wander_style(settings.interaction.wander_style)
        self._runtime.set_random_wander_enabled(settings.interaction.random_wander)
        self._runtime.set_screen_edge_dock_enabled(settings.interaction.screen_edge_dock)
        self._runtime.set_window_attachment_enabled(settings.interaction.window_attachment)
        self._runtime.set_dock_scope(settings.interaction.dock_scope)
        self._canvas.set_fps_limit(settings.display.fps_limit)
        self._canvas.set_vsync_enabled(settings.display.vsync)
        self._window_attachment_native.set_always_on_top(settings.window.always_on_top)
        self._auxiliary.set_always_on_top(
            self._platform,
            settings.window.always_on_top,
        )
        self._auxiliary.apply_theme(settings.ui.theme)
        self._toolbar.set_always_on_top(settings.window.always_on_top)
        self._toolbar.set_mouse_follow(settings.interaction.mouse_follow)
        self._toolbar.set_stroll(settings.interaction.random_wander)
        self._set_full_input_passthrough(settings.window.full_input_passthrough)
        self._set_show_on_all_spaces(settings.window.show_on_all_spaces)

    def _reset_pet_position(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        rect = screen.availableGeometry()
        size = self.size()
        self._move_pet_window(
            QPoint(
                rect.center().x() - size.width() // 2,
                rect.center().y() - size.height() // 2,
            )
        )

    def _screen_geometry_for_scope(self, position: QPoint, size: QSize) -> QRect | None:
        center = QPoint(
            position.x() + size.width() // 2,
            position.y() + size.height() // 2,
        )
        screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        if screen is None:
            return None
        if self._settings.settings.interaction.dock_scope == "screen":
            return screen.geometry()
        return screen.availableGeometry()
