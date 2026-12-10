"""Reusable widgets for the settings window."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

with redirect_stdout(StringIO()):
    from qfluentwidgets import (
        BodyLabel,
        CaptionLabel,
        ScrollArea,
        SettingCard,
        SettingCardGroup,
    )

from dororo.i18n import t
from dororo.ui.constants import MarqueeConstants


class SettingsPage(ScrollArea):
    """A transparent scrolling surface containing Fluent setting groups."""

    def __init__(self, route_key: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName(route_key)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(ScrollArea.Shape.NoFrame)

        self.content = QWidget(self)
        self.content.setObjectName("settingsPageContent")
        self.layout = QVBoxLayout(self.content)
        self.layout.setContentsMargins(28, 20, 28, 28)
        self.layout.setSpacing(24)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(self.content)

    def add_group(self, group: SettingCardGroup) -> None:
        self.layout.addWidget(group)

    def finish(self) -> None:
        self.layout.addStretch(1)


class ControlSettingCard(SettingCard):
    """A regular setting card with one Fluent input control on the right."""

    def set_control(self, control: QWidget, minimum_width: int = 170) -> QWidget:
        control.setMinimumWidth(minimum_width)
        self.hBoxLayout.addWidget(control, 0, Qt.AlignmentFlag.AlignRight)
        self.hBoxLayout.addSpacing(16)
        return control


class MarqueeLabel(QLabel):
    """Single-line label that scrolls overflowing text inside a fixed width."""

    _INTERVAL_MS = MarqueeConstants.INTERVAL_MS
    _STEP_PX = MarqueeConstants.STEP_PX
    _GAP_PX = MarqueeConstants.GAP_PX

    def __init__(
        self,
        text: str,
        parent: QWidget | None = None,
        *,
        strong: bool = False,
        caption: bool = False,
    ) -> None:
        super().__init__("", parent)
        self._full_text = ""
        self._offset = 0
        self._timer = QTimer(self)
        self._timer.setInterval(self._INTERVAL_MS)
        self._timer.timeout.connect(self._advance)
        font = self.font()
        if strong:
            font.setBold(True)
        if caption:
            font.setPointSize(max(9, font.pointSize() - 1))
        self.setFont(font)
        if caption:
            self.setProperty("marqueeCaption", True)
        self.setWordWrap(False)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:
        self._full_text = text
        self.setToolTip(text)
        super().setText("")
        self._offset = 0
        self._update_timer()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(0, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._offset = 0
        self._update_timer()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._update_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def paintEvent(self, event) -> None:
        del event
        if not self._full_text:
            return

        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.setClipRect(self.contentsRect())
        metrics = self.fontMetrics()
        text_width = metrics.horizontalAdvance(self._full_text)
        rect = self.contentsRect()
        baseline = (rect.height() + metrics.ascent() - metrics.descent()) // 2

        if text_width <= rect.width():
            painter.drawText(
                rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._full_text
            )
            return

        first_x = -self._offset
        second_x = first_x + text_width + self._GAP_PX
        painter.drawText(first_x, baseline, self._full_text)
        painter.drawText(second_x, baseline, self._full_text)

    def _advance(self) -> None:
        text_width = self.fontMetrics().horizontalAdvance(self._full_text)
        if text_width <= self.contentsRect().width():
            self._timer.stop()
            self._offset = 0
            self.update()
            return
        self._offset = (self._offset + self._STEP_PX) % (text_width + self._GAP_PX)
        self.update()

    def _update_timer(self) -> None:
        if not self.isVisible():
            return
        text_width = self.fontMetrics().horizontalAdvance(self._full_text)
        if text_width > self.contentsRect().width():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()


class RoleListItem(QFrame):
    """Selectable visual entry used by the role library."""

    selected = Signal(str)

    def __init__(self, role: dict[str, str | bool], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.role_id = str(role["id"])
        self.setObjectName("settingsLibraryItem")
        self.setProperty("selected", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(72)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        name = str(role.get("name") or "").strip() or t("settings.role.unnamed")
        summary = str(role.get("summary") or "").strip() or t("settings.role.missing_summary")

        self._marker = BodyLabel(name[0], self)
        self._marker.setObjectName("settingsRoleMarker")
        self._marker.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._marker.setFixedSize(32, 32)

        self._name_label = MarqueeLabel(name, self, strong=True)
        self._summary_label = MarqueeLabel(summary, self, caption=True)
        self._active_label = CaptionLabel(t("settings.role.active"), self)
        self._active_label.setObjectName("settingsActiveLabel")
        self._active_label.hide()

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)
        text_layout.addWidget(self._name_label)
        text_layout.addWidget(self._summary_label)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)
        layout.addWidget(self._marker)
        layout.addLayout(text_layout, 1)
        layout.addWidget(self._active_label, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", bool(selected))
        self.style().unpolish(self)
        self.style().polish(self)

    def set_active(self, active: bool) -> None:
        self._active_label.setVisible(active)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.role_id)
        super().mouseReleaseEvent(event)


class ChatModelListItem(QFrame):
    """Selectable entry used by the chat-model configuration library."""

    selected = Signal(str)

    def __init__(self, config: dict[str, object], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config_id = str(config["id"])
        self.setObjectName("settingsLibraryItem")
        self.setProperty("selected", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(72)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        marker = BodyLabel("AI", self)
        marker.setObjectName("settingsChatModelMarker")
        marker.setAlignment(Qt.AlignmentFlag.AlignCenter)
        marker.setFixedSize(32, 32)
        name = str(config.get("name") or "").strip() or t("settings.chat_model.unnamed")
        model = str(config.get("model") or "").strip() or t(
            "settings.chat_model.missing_model_label"
        )
        name_label = MarqueeLabel(name, self, strong=True)
        model_label = MarqueeLabel(model, self, caption=True)
        self._active_label = CaptionLabel(t("settings.chat_model.active"), self)
        self._active_label.setObjectName("settingsActiveLabel")
        self._active_label.hide()

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)
        text_layout.addWidget(name_label)
        text_layout.addWidget(model_label)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)
        layout.addWidget(marker)
        layout.addLayout(text_layout, 1)
        layout.addWidget(self._active_label, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", bool(selected))
        self.style().unpolish(self)
        self.style().polish(self)

    def set_active(self, active: bool) -> None:
        self._active_label.setVisible(active)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.config_id)
        super().mouseReleaseEvent(event)
