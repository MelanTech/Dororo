"""Small floating chat bubble that follows the desktop pet."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QGuiApplication, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QSizeGrip,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from dororo.i18n import t
from dororo.ui.constants import ChatBubbleConstants
from dororo.ui.styles import load_stylesheet, set_style_property


class ChatBubbleWindow(QWidget):
    """Display only the latest assistant reply in a pet-following bubble."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        flags = (
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setWindowFlags(flags)
        self.setObjectName("chatBubbleWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet(load_stylesheet("chat_bubble.qss"))

        self._latest_text = ""
        self._pet_geometry = QRect()
        self._dock_edge: str | None = None
        self._resizing_internally = False
        self._user_resized = False
        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self.hide)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._panel = QFrame(self)
        self._panel.setObjectName("chatBubblePanel")
        root.addWidget(self._panel)

        panel_layout = QVBoxLayout(self._panel)
        panel_layout.setContentsMargins(14, 12, 10, 12)
        panel_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.addStretch(1)
        self._close_button = QPushButton("×", self._panel)
        self._close_button.setObjectName("chatBubbleCloseButton")
        self._close_button.setFixedSize(22, 22)
        self._close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_button.clicked.connect(self.hide)
        header.addWidget(self._close_button)
        panel_layout.addLayout(header)

        self._content = QTextBrowser(self._panel)
        self._content.setObjectName("chatBubbleContent")
        self._content.setOpenExternalLinks(False)
        self._content.setFrameShape(QFrame.Shape.NoFrame)
        self._content.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._content.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._content.setMinimumHeight(56)
        panel_layout.addWidget(self._content)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch(1)
        self._size_grip = QSizeGrip(self._panel)
        footer.addWidget(self._size_grip, 0, Qt.AlignmentFlag.AlignRight)
        panel_layout.addLayout(footer)

        self._resize_window(
            ChatBubbleConstants.DEFAULT_WIDTH,
            ChatBubbleConstants.DEFAULT_HEIGHT,
        )
        self._apply_theme("system")

    def set_always_on_top(self, enabled: bool) -> None:
        """Keep chat replies readable above ordinary application windows."""
        del enabled
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        if self.isVisible():
            self.show()
            self.raise_()
            self.position_near_pet(self._pet_geometry, self._dock_edge)

    def apply_theme(self, theme: str) -> None:
        self._apply_theme(theme)

    def show_pending(self, pet_geometry: QRect, dock_edge: str | None = None) -> None:
        self._auto_hide_timer.stop()
        self._latest_text = ""
        self._content.setPlainText(t("chat.thinking"))
        self._resize_to_content()
        self.position_near_pet(pet_geometry, dock_edge)
        self.show()
        self.raise_()

    def append_delta(self, text: str) -> None:
        self._auto_hide_timer.stop()
        self._latest_text += text
        self._content.setPlainText(self._latest_text)
        self._scroll_to_bottom()
        self._resize_to_content()
        self.position_near_pet(self._pet_geometry, self._dock_edge)
        if not self.isVisible():
            self.show()

    def finish(self, text: str) -> None:
        if text and not self._latest_text:
            self._latest_text = text
            self._content.setPlainText(text)
        self._scroll_to_bottom()
        self._resize_to_content()
        self.position_near_pet(self._pet_geometry, self._dock_edge)

    def show_error(self, message: str, pet_geometry: QRect, dock_edge: str | None = None) -> None:
        self._auto_hide_timer.stop()
        self._latest_text = ""
        self._content.setPlainText(message)
        self._resize_to_content()
        self.position_near_pet(pet_geometry, dock_edge)
        self.show()
        self.raise_()

    def show_context_cleared(
        self,
        pet_geometry: QRect,
        dock_edge: str | None = None,
    ) -> None:
        self._latest_text = ""
        self._content.setPlainText(t("chat.context_cleared"))
        self._resize_to_content()
        self.position_near_pet(pet_geometry, dock_edge)
        self.show()
        self.raise_()
        self._auto_hide_timer.start(1400)

    def position_near_pet(self, pet_geometry: QRect, dock_edge: str | None = None) -> None:
        if pet_geometry.isNull():
            return
        self._pet_geometry = QRect(pet_geometry)
        self._dock_edge = dock_edge
        screen = QGuiApplication.screenAt(pet_geometry.center()) or QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else QRect()

        size = self._apply_size_constraints(pet_geometry, dock_edge)

        x, y = self._position_for_edge(pet_geometry, size, dock_edge)

        if available.isValid():
            if x < available.left():
                x = available.left() + ChatBubbleConstants.FREE_MARGIN
            elif x + size.width() > available.right():
                x = available.right() - size.width() - ChatBubbleConstants.FREE_MARGIN
            if y < available.top():
                y = pet_geometry.bottom() + ChatBubbleConstants.FREE_MARGIN
            if y + size.height() > available.bottom():
                y = available.bottom() - size.height() - ChatBubbleConstants.FREE_MARGIN

        self.move(QPoint(x, y))
        if self.isVisible():
            self.raise_()

    def apply_dock_constraints(
        self,
        pet_geometry: QRect,
        dock_edge: str | None,
    ) -> None:
        """Immediately constrain an already visible bubble after a dock-state change."""
        if pet_geometry.isNull():
            return
        self.position_near_pet(pet_geometry, dock_edge)

    def _position_for_edge(
        self,
        pet_geometry: QRect,
        size,
        dock_edge: str | None,
    ) -> tuple[int, int]:
        if dock_edge == "top":
            return (
                pet_geometry.center().x() - size.width() // 2,
                pet_geometry.bottom() - self._dock_overlap(pet_geometry),
            )
        if dock_edge == "bottom":
            return (
                pet_geometry.center().x() - size.width() // 2,
                pet_geometry.top() - size.height() + self._dock_overlap(pet_geometry),
            )
        if dock_edge == "left":
            return (
                pet_geometry.right() - self._dock_overlap(pet_geometry),
                pet_geometry.center().y() - size.height() // 2,
            )
        if dock_edge == "right":
            return (
                pet_geometry.left() - size.width() + self._dock_overlap(pet_geometry),
                pet_geometry.center().y() - size.height() // 2,
            )
        return (
            pet_geometry.center().x() - size.width() // 2,
            pet_geometry.top() - size.height() - ChatBubbleConstants.FREE_MARGIN,
        )

    def _dock_overlap(self, pet_geometry: QRect) -> int:
        return round(
            min(pet_geometry.width(), pet_geometry.height())
            * ChatBubbleConstants.DOCK_OVERLAP_RATIO
        )

    def _apply_size_constraints(self, pet_geometry: QRect, dock_edge: str | None) -> QSize:
        if dock_edge in {"top", "bottom"}:
            width = max(1, pet_geometry.width())
            min_height = min(ChatBubbleConstants.MIN_HEIGHT, max(1, pet_geometry.height()))
            max_height = max(min_height, pet_geometry.height())
            height = max(min_height, min(self.height(), max_height))
            self.setMinimumSize(width, min_height)
            self.setMaximumSize(width, max_height)
            self._size_grip.setVisible(True)
            self._resize_window(width, height)
            return QSize(width, height)

        if dock_edge in {"left", "right"}:
            height = max(1, pet_geometry.height())
            min_width = min(ChatBubbleConstants.MIN_WIDTH, max(1, pet_geometry.width()))
            max_width = max(min_width, pet_geometry.width())
            width = max(min_width, min(self.width(), max_width))
            self.setMinimumSize(min_width, height)
            self.setMaximumSize(max_width, height)
            self._size_grip.setVisible(True)
            self._resize_window(width, height)
            return QSize(width, height)

        self.setMinimumSize(
            ChatBubbleConstants.MIN_WIDTH,
            ChatBubbleConstants.MIN_HEIGHT,
        )
        self.setMaximumSize(
            ChatBubbleConstants.MAX_UNBOUNDED_SIZE,
            ChatBubbleConstants.MAX_UNBOUNDED_SIZE,
        )
        self._size_grip.setVisible(True)
        width = max(ChatBubbleConstants.MIN_WIDTH, self.width())
        height = max(ChatBubbleConstants.MIN_HEIGHT, self.height())
        if width != self.width() or height != self.height():
            self._resize_window(width, height)
        return QSize(width, height)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._resizing_internally:
            return
        self._user_resized = True
        if not self._pet_geometry.isNull():
            size = self._apply_size_constraints(self._pet_geometry, self._dock_edge)
            self.move(QPoint(*self._position_for_edge(self._pet_geometry, size, self._dock_edge)))

    def _resize_window(self, width: int, height: int) -> None:
        self._resizing_internally = True
        try:
            self.resize(width, height)
        finally:
            self._resizing_internally = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._auto_hide_timer.stop()
        event.accept()

    def _resize_to_content(self) -> None:
        if self._user_resized:
            self._apply_size_constraints(self._pet_geometry, self._dock_edge)
            return
        document = self._content.document()
        document.setTextWidth(ChatBubbleConstants.DEFAULT_WIDTH - 32)
        content_height = round(document.size().height()) + 58
        self._resize_window(
            ChatBubbleConstants.DEFAULT_WIDTH,
            max(
                ChatBubbleConstants.MIN_HEIGHT,
                min(ChatBubbleConstants.AUTO_MAX_HEIGHT, content_height),
            ),
        )

    def _scroll_to_bottom(self) -> None:
        scrollbar = self._content.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _apply_theme(self, theme: str) -> None:
        theme_name = "dark" if theme == "dark" else "light"
        for widget in (self._panel, self._content, self._close_button):
            set_style_property(widget, "theme", theme_name)
