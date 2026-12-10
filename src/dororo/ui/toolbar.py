"""Floating desktop-pet toolbar built on top of QFluentWidgets buttons."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPushButton,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from dororo.i18n import t
from dororo.resources import resource_path
from dororo.ui.constants import ToolbarConstants
from dororo.ui.styles import load_stylesheet


class InteractionCheckBox(QCheckBox):
    """A menu checkbox with a deterministic square indicator and white checkmark."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._indicator_size = 20
        self._font_size = 16
        self._hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_metrics(self, indicator_size: int, font_size: int) -> None:
        """Scale the checkmark and label with the toolbar."""
        self._indicator_size = indicator_size
        self._font_size = font_size
        self.update()

    def paintEvent(self, _event) -> None:
        """Draw the original-style square checkbox rather than a platform checkmark."""
        del _event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(232, 160, 192, 24))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, -1, -1), 6, 6)

        indicator_y = (self.height() - self._indicator_size) / 2
        indicator_x = max(4, self._font_size // 3)
        indicator_rect = QRectF(
            indicator_x,
            indicator_y,
            self._indicator_size,
            self._indicator_size,
        )

        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#e8a0c0"))
            painter.drawRoundedRect(indicator_rect, 3, 3)
            painter.setPen(QPen(QColor("white"), max(1.5, self._indicator_size * 0.12)))
            painter.drawLine(
                QPointF(
                    indicator_x + self._indicator_size * 0.22,
                    indicator_y + self._indicator_size * 0.52,
                ),
                QPointF(
                    indicator_x + self._indicator_size * 0.44,
                    indicator_y + self._indicator_size * 0.74,
                ),
            )
            painter.drawLine(
                QPointF(
                    indicator_x + self._indicator_size * 0.44,
                    indicator_y + self._indicator_size * 0.74,
                ),
                QPointF(
                    indicator_x + self._indicator_size * 0.79,
                    indicator_y + self._indicator_size * 0.30,
                ),
            )
            text_color = QColor("#df91b3")
        else:
            painter.setPen(QPen(QColor("#b9b7bb"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(indicator_rect.adjusted(1, 1, -1, -1), 3, 3)
            text_color = QColor("#8f8d92")

        font = QFont("PingFang SC")
        font.setPixelSize(self._font_size)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(text_color)
        text_rect = QRectF(
            indicator_x + self._indicator_size + max(6, self._font_size // 3),
            0,
            self.width() - indicator_x - self._indicator_size,
            self.height(),
        )
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter, self.text())

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)


class ToolbarIconButton(QPushButton):
    """Icon button that tints SVG assets for normal, hover, and active states."""

    _NORMAL_COLOR = "#9e9da0"
    _HOVER_COLOR = "#d884aa"
    _ACTIVE_COLOR = "#df91b3"
    _PRESSED_COLOR = "#c8759d"
    _ICON_CACHE: dict[tuple[str, str, int, float], QIcon] = {}

    def __init__(self, icon_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_path = icon_path
        self._icon_dimension = ToolbarConstants.BASE_BUTTON_ICON_SIZE
        self._active_icon = False
        self._hovered = False
        self._pressed = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_icon()

    def set_icon_dimension(self, size: int) -> None:
        if self._icon_dimension == size:
            return
        self._icon_dimension = size
        self.setIconSize(QSize(size, size))
        self._refresh_icon()

    def set_active_icon(self, active: bool) -> None:
        if self._active_icon == active:
            return
        self._active_icon = active
        self._refresh_icon()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._refresh_icon()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._pressed = False
        self._refresh_icon()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._pressed = event.button() == Qt.MouseButton.LeftButton
        self._refresh_icon()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False
        self._refresh_icon()
        super().mouseReleaseEvent(event)

    def _state_color(self) -> str:
        if self._pressed:
            return self._PRESSED_COLOR
        if self._hovered:
            return self._HOVER_COLOR
        if self._active_icon:
            return self._ACTIVE_COLOR
        return self._NORMAL_COLOR

    def _refresh_icon(self) -> None:
        self.setIcon(
            self._render_icon(
                self._icon_path,
                self._state_color(),
                self._icon_dimension,
                max(1.0, self.devicePixelRatioF()),
            )
        )

    @classmethod
    def _render_icon(cls, path: Path, color: str, size: int, device_pixel_ratio: float) -> QIcon:
        cache_key = (str(path), color, size, device_pixel_ratio)
        if cache_key in cls._ICON_CACHE:
            return cls._ICON_CACHE[cache_key]
        svg = path.read_text(encoding="utf-8").replace("currentColor", color)
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        physical_size = max(1, round(size * device_pixel_ratio))
        pixmap = QPixmap(physical_size, physical_size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter, QRectF(0, 0, physical_size, physical_size))
        painter.end()
        pixmap.setDevicePixelRatio(device_pixel_ratio)
        icon = QIcon(pixmap)
        cls._ICON_CACHE[cache_key] = icon
        return icon


class PetToolbar(QFrame):
    """A compact text toolbar mirroring the original Dororo desktop-pet controls."""

    always_on_top_changed = Signal(bool)
    stroll_changed = Signal(bool)
    mouse_follow_changed = Signal(bool)
    chat_requested = Signal()
    chat_send_requested = Signal(str)
    chat_clear_context_requested = Signal()
    settings_requested = Signal()
    exit_requested = Signal()

    _ICON_DIR = resource_path("icons")
    _TOOLBAR_ICONS = {
        "always_on_top": "toolbar_pin.svg",
        "interact": "toolbar_interact.svg",
        "chat": "toolbar_chat.svg",
        "settings": "toolbar_settings.svg",
        "exit": "toolbar_exit.svg",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("petToolbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(load_stylesheet("toolbar.qss"))
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(70, 52, 62, 42))
        self.setGraphicsEffect(shadow)

        self._buttons: dict[str, ToolbarIconButton] = {}
        self._interaction_menu = self._create_interaction_menu()
        self._active_name = "always_on_top"
        self._always_on_top_enabled = True

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.setStackingMode(QStackedLayout.StackingMode.StackOne)
        self._toolbar_page = QWidget(self)
        self._chat_page = QWidget(self)
        self._layout = QHBoxLayout(self._toolbar_page)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._chat_layout = QHBoxLayout(self._chat_page)

        self._add_button("always_on_top", self._on_always_on_top_clicked)
        self._add_button("interact", self._show_interaction_menu)
        self._add_button("chat", self._on_chat_clicked)
        self._add_button("settings", self._on_settings_clicked)
        self._divider = QFrame(self._toolbar_page)
        self._divider.setObjectName("petToolbarDivider")
        self._divider.setFrameShape(QFrame.Shape.VLine)
        self._layout.addWidget(self._divider)
        self._add_button("exit", self.exit_requested.emit)
        self._build_chat_page()
        self._stack.addWidget(self._toolbar_page)
        self._stack.addWidget(self._chat_page)
        self.set_scale_factor(1.0)
        self._set_active("always_on_top")

    def set_always_on_top(self, enabled: bool) -> None:
        """Synchronize the visual pinned state with the platform window state."""
        self._always_on_top_enabled = bool(enabled)
        self._refresh_active_buttons()

    def set_mouse_follow(self, enabled: bool) -> None:
        """Synchronize the interaction menu state without emitting a new signal."""
        self._mouse_follow_checkbox.blockSignals(True)
        self._mouse_follow_checkbox.setChecked(enabled)
        self._mouse_follow_checkbox.blockSignals(False)

    def set_stroll(self, enabled: bool) -> None:
        """Synchronize the idle-wander state without emitting a new signal."""
        self._stroll_checkbox.blockSignals(True)
        self._stroll_checkbox.setChecked(enabled)
        self._stroll_checkbox.blockSignals(False)

    def set_settings_open(self, enabled: bool) -> None:
        """Reflect whether the standalone settings window is visible."""
        if enabled:
            self._set_active("settings")
        elif self._active_name == "settings":
            self._set_active("")

    def retranslate_ui(self) -> None:
        """Refresh static toolbar text after the selected UI language changes."""
        for name, button in self._buttons.items():
            self._set_button_label(button, f"toolbar.{name}")
        self._chat_input.setPlaceholderText(t("toolbar.chat_placeholder"))
        self._send_button.setToolTip(t("toolbar.chat_send"))
        self._clear_button.setToolTip(t("toolbar.chat_clear_context"))
        self._back_button.setToolTip(t("toolbar.back"))
        self._stroll_checkbox.setText(t("toolbar.stroll"))
        self._mouse_follow_checkbox.setText(t("toolbar.mouse_follow"))
        self._refresh_active_buttons()

    def hide_transient_menu(self) -> None:
        """Close the interaction menu before the toolbar becomes unavailable."""
        self._interaction_menu.hide()
        self.show_toolbar_page()
        self._set_active("always_on_top" if self._always_on_top_enabled else "")

    def set_scale_factor(self, scale: float) -> None:
        """Scale the compact toolbar with its parent desktop-pet window."""
        scale = max(ToolbarConstants.MIN_SCALE, min(ToolbarConstants.MAX_SCALE, scale))
        frame_height = max(
            ToolbarConstants.MIN_HEIGHT,
            round(ToolbarConstants.BASE_HEIGHT * scale),
        )
        vertical_margin = max(
            ToolbarConstants.MIN_VERTICAL_PADDING,
            round(ToolbarConstants.VERTICAL_PADDING * scale),
        )
        button_height = max(
            ToolbarConstants.MIN_BUTTON_HEIGHT,
            frame_height - vertical_margin * 2,
        )
        self.setFixedHeight(frame_height)
        self._layout.setContentsMargins(
            max(
                ToolbarConstants.MIN_HORIZONTAL_PADDING,
                round(ToolbarConstants.HORIZONTAL_PADDING * scale),
            ),
            vertical_margin,
            max(
                ToolbarConstants.MIN_HORIZONTAL_PADDING,
                round(ToolbarConstants.HORIZONTAL_PADDING * scale),
            ),
            vertical_margin,
        )
        self._layout.setSpacing(max(1, round(ToolbarConstants.BUTTON_SPACING * scale)))

        font_size = min(
            button_height - 8,
            max(ToolbarConstants.MIN_FONT_SIZE, round(ToolbarConstants.BASE_FONT_SIZE * scale)),
        )
        toolbar_icon_size = max(
            ToolbarConstants.MIN_BUTTON_ICON_SIZE,
            round(ToolbarConstants.BASE_BUTTON_ICON_SIZE * scale),
        )
        for button in self._buttons.values():
            button.setFixedHeight(button_height)
            button.setMaximumWidth(button_height)
            button.setMinimumWidth(0)
            button.set_icon_dimension(toolbar_icon_size)
            button.setStyleSheet(f"QPushButton#petToolbarButton {{ font-size: {font_size}px; }}")
        self._divider.setFixedHeight(max(12, round(button_height * 0.44)))
        chat_button_size = max(
            ToolbarConstants.MIN_CHAT_BUTTON_SIZE,
            round(ToolbarConstants.BASE_CHAT_BUTTON_SIZE * scale),
        )
        chat_icon_size = max(
            ToolbarConstants.MIN_CHAT_ICON_SIZE,
            round(ToolbarConstants.BASE_CHAT_ICON_SIZE * scale),
        )
        self._chat_input.setFixedHeight(button_height)
        self._chat_input.setStyleSheet(f"QLineEdit#petChatInput {{ font-size: {font_size}px; }}")
        for button in self._chat_buttons:
            button.setFixedSize(chat_button_size, chat_button_size)
            button.set_icon_dimension(chat_icon_size)
        self._chat_layout.setContentsMargins(
            max(
                ToolbarConstants.MIN_HORIZONTAL_PADDING,
                round(ToolbarConstants.CHAT_HORIZONTAL_PADDING * scale),
            ),
            vertical_margin,
            max(
                ToolbarConstants.MIN_HORIZONTAL_PADDING,
                round(ToolbarConstants.CHAT_HORIZONTAL_PADDING * scale),
            ),
            vertical_margin,
        )
        self._chat_layout.setSpacing(max(2, round(ToolbarConstants.CHAT_BUTTON_SPACING * scale)))
        self._scale_interaction_menu(scale)

    def _add_button(self, name: str, callback) -> ToolbarIconButton:
        button = ToolbarIconButton(self._ICON_DIR / self._TOOLBAR_ICONS[name], self)
        button.setObjectName("petToolbarButton")
        self._set_button_label(button, f"toolbar.{name}")
        button.clicked.connect(callback)
        self._layout.addWidget(button, 1, Qt.AlignmentFlag.AlignVCenter)
        self._buttons[name] = button
        return button

    @staticmethod
    def _set_button_label(button: QPushButton, key: str) -> None:
        label = t(key)
        button.setText("")
        button.setToolTip(label)
        button.setAccessibleName(label)

    def _build_chat_page(self) -> None:
        self._chat_input = QLineEdit(self._chat_page)
        self._chat_input.setObjectName("petChatInput")
        self._chat_input.setPlaceholderText(t("toolbar.chat_placeholder"))
        self._chat_input.returnPressed.connect(self._send_chat_message)
        self._chat_layout.addWidget(self._chat_input, 1)

        self._send_button = self._add_chat_icon_button(
            "toolbar_send.svg",
            t("toolbar.chat_send"),
            self._send_chat_message,
        )
        self._clear_button = self._add_chat_icon_button(
            "toolbar_clear.svg",
            t("toolbar.chat_clear_context"),
            self.chat_clear_context_requested.emit,
        )
        self._back_button = self._add_chat_icon_button(
            "toolbar_back.svg",
            t("toolbar.back"),
            self.show_toolbar_page,
        )
        self._chat_buttons = [
            self._send_button,
            self._clear_button,
            self._back_button,
        ]
        for button in self._chat_buttons:
            self._chat_layout.addWidget(button)

    def _add_chat_icon_button(self, icon_name: str, tooltip: str, callback) -> ToolbarIconButton:
        button = ToolbarIconButton(self._ICON_DIR / icon_name, self._chat_page)
        button.setObjectName("petChatButton")
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.clicked.connect(callback)
        return button

    def show_toolbar_page(self) -> None:
        """Return from the compact chat bar to the normal toolbar controls."""
        self._stack.setCurrentWidget(self._toolbar_page)
        self._set_active("")

    def _create_interaction_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setObjectName("petToolbarMenu")
        menu.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
        self._interaction_content = QWidget(menu)
        self._interaction_content.setObjectName("petInteractionContent")
        layout = QVBoxLayout(self._interaction_content)
        self._stroll_checkbox = InteractionCheckBox(t("toolbar.stroll"), self._interaction_content)
        self._mouse_follow_checkbox = InteractionCheckBox(
            t("toolbar.mouse_follow"),
            self._interaction_content,
        )
        self._mouse_follow_checkbox.setChecked(True)
        self._stroll_checkbox.toggled.connect(self.stroll_changed.emit)
        self._mouse_follow_checkbox.toggled.connect(self.mouse_follow_changed.emit)
        layout.addWidget(self._stroll_checkbox)
        layout.addWidget(self._mouse_follow_checkbox)

        content_action = QWidgetAction(menu)
        content_action.setDefaultWidget(self._interaction_content)
        menu.addAction(content_action)
        menu.aboutToHide.connect(lambda: self._set_active(""))
        return menu

    def _scale_interaction_menu(self, scale: float) -> None:
        menu_width = max(
            ToolbarConstants.MIN_MENU_WIDTH,
            round(ToolbarConstants.BASE_MENU_WIDTH * scale),
        )
        row_height = max(
            ToolbarConstants.MIN_MENU_ROW_HEIGHT,
            round(ToolbarConstants.BASE_MENU_ROW_HEIGHT * scale),
        )
        margin = max(
            ToolbarConstants.MIN_MENU_PADDING,
            round(ToolbarConstants.MENU_PADDING * scale),
        )
        font_size = max(
            ToolbarConstants.MIN_FONT_SIZE,
            round(ToolbarConstants.BASE_MENU_FONT_SIZE * scale),
        )
        indicator_size = max(
            ToolbarConstants.MIN_INDICATOR_SIZE,
            round(ToolbarConstants.BASE_INDICATOR_SIZE * scale),
        )
        content_height = row_height * 2 + margin * 2

        self._interaction_menu.setFixedWidth(menu_width)
        self._interaction_content.setFixedSize(menu_width - margin * 2, content_height)
        layout = self._interaction_content.layout()
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(max(1, round(ToolbarConstants.MENU_ROW_SPACING * scale)))
        for checkbox in (self._stroll_checkbox, self._mouse_follow_checkbox):
            checkbox.setFixedHeight(row_height)
            checkbox.set_metrics(indicator_size, font_size)

    def _on_always_on_top_clicked(self) -> None:
        enabled = not self._always_on_top_enabled
        self._always_on_top_enabled = enabled
        self._refresh_active_buttons()
        self.always_on_top_changed.emit(enabled)

    def _show_interaction_menu(self) -> None:
        self._set_active("interact")
        button = self._buttons["interact"]
        menu_size = self._interaction_menu.sizeHint()
        menu_position = self.mapToGlobal(
            QPoint(
                button.x() + (button.width() - menu_size.width()) // 2,
                -menu_size.height(),
            )
        )
        self._interaction_menu.popup(menu_position)
        QTimer.singleShot(0, lambda: self._align_interaction_menu(button))

    def _align_interaction_menu(self, button: QPushButton) -> None:
        """Align the displayed menu using its actual window geometry."""
        if not self._interaction_menu.isVisible():
            return
        button_center_x = button.mapToGlobal(button.rect().center()).x()
        toolbar_top_y = self.mapToGlobal(QPoint(0, 0)).y()
        self._interaction_menu.move(
            button_center_x - self._interaction_menu.width() // 2,
            toolbar_top_y - self._interaction_menu.height(),
        )

    def _on_chat_clicked(self) -> None:
        self._set_active("chat")
        self._interaction_menu.hide()
        self._stack.setCurrentWidget(self._chat_page)
        self._chat_input.setFocus(Qt.FocusReason.MouseFocusReason)
        self.chat_requested.emit()

    def _send_chat_message(self) -> None:
        text = self._chat_input.text().strip()
        if not text:
            return
        self.chat_send_requested.emit(text)
        self._chat_input.clear()

    def _on_settings_clicked(self) -> None:
        self._set_active("settings")
        self.settings_requested.emit()

    def _set_active(self, name: str) -> None:
        self._active_name = name
        self._refresh_active_buttons()

    def _refresh_active_buttons(self) -> None:
        """Keep the persistent pin state independent from transient page states."""
        for button_name, button in self._buttons.items():
            active = button_name == self._active_name or (
                button_name == "always_on_top" and self._always_on_top_enabled
            )
            button.setProperty("active", active)
            button.set_active_icon(active)
            button.style().unpolish(button)
            button.style().polish(button)
