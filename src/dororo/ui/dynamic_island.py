"""macOS island surface and app-local avatar drag."""

from __future__ import annotations

import logging

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QHideEvent,
    QIcon,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPixmap,
    QScreen,
    QShowEvent,
)
from PySide6.QtWidgets import QApplication, QToolButton, QToolTip, QWidget

from dororo.core.constants import WindowConstants, island_expanded_width_range
from dororo.i18n import t
from dororo.platform.macos_idle_sleep import IdleSleepAssertion
from dororo.platform.window_constraints import _native_window
from dororo.resources import icon_path

logger = logging.getLogger(__name__)


class _CoffeeButton(QToolButton):
    def paintEvent(self, event: QPaintEvent) -> None:
        if self.underMouse():
            size = min(self.width(), self.height())
            background = QRectF(
                (self.width() - size) / 2, (self.height() - size) / 2, size, size
            )
            with QPainter(self) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#343434"))
                painter.drawRoundedRect(background, 6, 6)
        super().paintEvent(event)


class DynamicIsland(QWidget):
    """Keep the avatar and the expanded panel in the same top-level window."""

    avatar_released = Signal(QPoint)
    avatar_preview_moved = Signal(QPoint)
    avatar_preview_ended = Signal()
    screen_width_changed = Signal(int)
    _PANEL_HEIGHT = 142
    _AVATAR_HIT_RECT = QRect(8, 4, 36, 36)
    _AVATAR_SIZE = 16

    def __init__(self) -> None:
        from AppKit import NSStatusBar

        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAccessibleName("Doro")
        self._avatar = QPixmap(str(icon_path("dororo_tray_windows.png")))
        self._avatar_visible = True
        self._press_position: QPoint | None = None
        self._dragging = False
        self._previewing = False
        self._screen: QScreen | None = None
        self._screen_window = None
        self._expanded = False
        self._collapsed_width = WindowConstants.DEFAULT_ISLAND_WIDTH_PT
        self._expanded_width: int | None = None
        self._show_on_all_spaces = True
        self._default_menu_height = round(NSStatusBar.systemStatusBar().thickness())
        self._menu_height = self._default_menu_height
        self._idle_sleep = IdleSleepAssertion()
        self._coffee_button = _CoffeeButton(self)
        self._coffee_button.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._coffee_button.setCheckable(True)
        coffee_icon = QIcon()
        coffee_icon.addFile(str(icon_path("island_coffee.svg")), state=QIcon.State.Off)
        coffee_icon.addFile(str(icon_path("island_coffee_on.svg")), state=QIcon.State.On)
        self._coffee_button.setIcon(coffee_icon)
        self._coffee_button.setIconSize(QSize(16, 16))
        self._coffee_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._coffee_button.setStyleSheet("QToolButton { background: transparent; border: none; }")
        self._coffee_button.clicked.connect(self._toggle_keep_awake)
        self._update_coffee_button()
        self._expansion = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._apply_expansion)
        # Inactive macOS tool windows may not receive Qt enter/leave events.
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(16)
        self._hover_timer.timeout.connect(self._update_hover)
        QApplication.instance().primaryScreenChanged.connect(self._set_screen)
        QApplication.instance().applicationStateChanged.connect(self._application_state_changed)
        QApplication.instance().aboutToQuit.connect(self._stop_keep_awake)
        self._set_screen(QGuiApplication.primaryScreen())

    def _update_coffee_button(self, error: str = "") -> None:
        active = self._idle_sleep.active
        hint = t("island.keep_awake.on" if active else "island.keep_awake.off")
        self._coffee_button.setChecked(active)
        self._coffee_button.setAccessibleName(t("island.keep_awake"))
        self._coffee_button.setAccessibleDescription(hint)
        self._coffee_button.setToolTip(f"{error}\n{hint}" if error else hint)

    def _toggle_keep_awake(self, checked: bool) -> None:
        error = ""
        if checked:
            try:
                self._idle_sleep.acquire()
            except (OSError, AttributeError) as exc:
                logger.warning("Could not prevent idle sleep: %s", exc)
                error = t("island.keep_awake.acquire_failed")
        else:
            error = self._stop_keep_awake()
        self._update_coffee_button(error)
        if error:
            button = self._coffee_button
            QToolTip.showText(button.mapToGlobal(button.rect().bottomLeft()), error, button)

    def _stop_keep_awake(self) -> str:
        try:
            self._idle_sleep.release()
        except OSError as exc:
            logger.warning("Could not release idle sleep assertion: %s", exc)
            return t("island.keep_awake.release_failed")
        return ""

    def set_show_on_all_spaces(self, enabled: bool) -> None:
        self._show_on_all_spaces = enabled
        self._configure_native_panel()

    def _configure_native_panel(self) -> None:
        from AppKit import (
            NSMainMenuWindowLevel,
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorMoveToActiveSpace,
            NSWindowStyleMaskNonactivatingPanel,
        )

        panel = _native_window(self)
        if panel is None:
            return
        style = panel.styleMask()
        if not style & NSWindowStyleMaskNonactivatingPanel:
            panel.setStyleMask_(style | NSWindowStyleMaskNonactivatingPanel)
            # Qt has already constructed this NSPanel. AppKit may leave the
            # WindowServer activation tag unchanged when setting the style later.
            set_prevents_activation = getattr(panel, "_setPreventsActivation_", None)
            if set_prevents_activation is not None:
                set_prevents_activation(True)
        panel.setBecomesKeyOnlyIfNeeded_(True)
        panel.setHidesOnDeactivate_(False)
        panel.setLevel_(NSMainMenuWindowLevel + 1)
        # Qt's default for tool panels moves them to the active Space. AppKit
        # treats that behavior and joining every Space as mutually exclusive.
        behavior = panel.collectionBehavior() & ~(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorMoveToActiveSpace
        )
        behavior |= (
            NSWindowCollectionBehaviorCanJoinAllSpaces
            if self._show_on_all_spaces
            else NSWindowCollectionBehaviorMoveToActiveSpace
        )
        panel.setCollectionBehavior_(behavior)

    def set_collapsed_width(self, width_pt: int) -> None:
        self._collapsed_width = width_pt
        self._apply_geometry()

    def set_expanded_width(self, width_pt: int | None) -> None:
        self._expanded_width = width_pt
        self._apply_geometry()

    @property
    def screen_width(self) -> int:
        return self._screen.geometry().width() if self._screen is not None else 0

    def _set_screen(self, screen: QScreen | None) -> None:
        if self._screen is screen:
            return
        if self._screen is not None:
            self._screen.availableGeometryChanged.disconnect(self._update_screen_geometry)
            self._screen.geometryChanged.disconnect(self._update_screen_geometry)
        self._screen = screen
        if screen is not None:
            screen.availableGeometryChanged.connect(self._update_screen_geometry)
            screen.geometryChanged.connect(self._update_screen_geometry)
            self._update_screen_geometry()
        else:
            self.screen_width_changed.emit(0)

    def _update_screen_geometry(self) -> None:
        bounds = self._screen.geometry()
        top_inset = self._screen.availableGeometry().top() - bounds.top()
        self._menu_height = top_inset or self._default_menu_height
        self.screen_width_changed.emit(bounds.width())
        self._apply_geometry()

    def _surface_geometry(self, expansion: float) -> QRect:
        bounds = self._screen.geometry()
        available = self._screen.availableGeometry()
        minimum_width, width_limit = island_expanded_width_range(
            bounds.width(), self._collapsed_width
        )
        minimum_growth = WindowConstants.ISLAND_MIN_WIDTH_GROWTH_PT
        collapsed_width = min(self._collapsed_width, max(1, width_limit - minimum_growth))
        target_width = self._expanded_width
        if target_width is None:
            target_width = self._collapsed_width + WindowConstants.ISLAND_AUTO_WIDTH_GROWTH_PT
        expanded_width = min(width_limit, max(minimum_width, target_width))
        width = collapsed_width + round((expanded_width - collapsed_width) * expansion)
        height = self._menu_height + round((self._PANEL_HEIGHT - self._menu_height) * expansion)
        return QRect(
            bounds.x() + (bounds.width() - width) // 2,
            bounds.top(),
            width,
            min(height, available.bottom() - bounds.top() + 1),
        )

    def _apply_expansion(self, expansion: float) -> None:
        self._expansion = expansion
        self._apply_geometry()

    def _apply_geometry(self) -> None:
        if self._screen is not None:
            self.setGeometry(self._surface_geometry(self._expansion))
            button_height = min(24, self._menu_height)
            self._coffee_button.setGeometry(
                self.width() - 40, (self._menu_height - button_height) // 2, 28, button_height
            )
        self.update()

    def _avatar_hit_rect(self) -> QRect:
        return self._AVATAR_HIT_RECT

    def _update_hover(self) -> None:
        if self._screen is None:
            return
        region = self._surface_geometry(float(self._expanded))
        self._set_expanded(region.contains(QCursor.pos()))

    def _set_expanded(self, expanded: bool) -> None:
        if expanded == self._expanded:
            return
        self._expanded = expanded
        self._animation.stop()
        self._animation.setStartValue(self._expansion)
        self._animation.setEndValue(float(expanded))
        self._animation.start()

    def showEvent(self, event: QShowEvent) -> None:
        self._update_coffee_button()
        self._configure_native_panel()
        window = self.windowHandle()
        if window is not None and window is not self._screen_window:
            self._screen_window = window
            window.screenChanged.connect(self._set_screen)
            self._set_screen(window.screen())
        super().showEvent(event)
        self._update_hover()
        self._hover_timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        self._update_coffee_button(self._stop_keep_awake())
        self._cancel_drag()
        self._hover_timer.stop()
        self._animation.stop()
        self._expanded = False
        self._apply_expansion(0.0)
        super().hideEvent(event)

    @property
    def avatar_visible(self) -> bool:
        return self._avatar_visible

    def set_avatar_visible(self, visible: bool) -> None:
        self._avatar_visible = visible
        self._cancel_drag()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#000000"))
        radius = self._menu_height / 2
        surface = QPainterPath()
        surface.addRoundedRect(QRectF(0, -radius, self.width(), self.height() + radius), radius, radius)
        painter.drawPath(surface)
        if self._avatar_visible and not self._previewing:
            scale = self.devicePixelRatioF()
            y = round((self._menu_height - self._AVATAR_SIZE) * scale / 2) / scale
            hit_rect = self._avatar_hit_rect()
            x = hit_rect.x() + (hit_rect.width() - self._AVATAR_SIZE) / 2
            avatar_rect = QRectF(x, y, self._AVATAR_SIZE, self._AVATAR_SIZE)
            painter.drawPixmap(avatar_rect, self._avatar, QRectF(self._avatar.rect()))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._avatar_visible
            and self._avatar_hit_rect().contains(event.position().toPoint())
        ):
            self._press_position = event.globalPosition().toPoint()
            QApplication.instance().installEventFilter(self)
            self.grabMouse()
            # The panel can take keyboard input for Esc without activating Dororo.
            self.activateWindow()
            self.setFocus()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._press_position is not None:
            position = event.globalPosition().toPoint()
            delta = position - self._press_position
            if delta.manhattanLength() >= QApplication.startDragDistance():
                self._dragging = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._dragging:
                if not self.geometry().contains(position):
                    if not self._previewing:
                        self._previewing = True
                        self.update()
                    self.avatar_preview_moved.emit(position)
                else:
                    self._end_preview()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._press_position is not None:
            position = event.globalPosition().toPoint()
            released_outside = self._dragging and not self.geometry().contains(position)
            if released_outside:
                self._set_expanded(False)
                self.avatar_released.emit(position)
            self._cancel_drag()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # Showing the preview can transfer Qt focus within the same application.
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self._cancel_drag()
            return True
        return super().eventFilter(watched, event)

    def _application_state_changed(self, state: Qt.ApplicationState) -> None:
        if state != Qt.ApplicationState.ApplicationActive:
            self._cancel_drag()

    def _cancel_drag(self) -> None:
        if self._press_position is not None:
            QApplication.instance().removeEventFilter(self)
        self._press_position = None
        self._dragging = False
        if self.mouseGrabber() is self:
            self.releaseMouse()
        self.unsetCursor()
        self._end_preview()

    def _end_preview(self) -> None:
        if self._previewing:
            self._previewing = False
            self.update()
            self.avatar_preview_ended.emit()
