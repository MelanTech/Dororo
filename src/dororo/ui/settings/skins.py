"""Browse locally installed skins and explicitly apply a selection."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap, QShowEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from dororo.i18n import t
from dororo.render.model_paths import discover_models, model_id


class SkinsPage(QWidget):
    def __init__(self, current: Callable[[], Path | None], apply: Callable[[Path], None] | None):
        super().__init__()
        self._current = current
        self._apply = apply
        self._images: dict[Path, QPixmap] = {}
        self._list = QListWidget()
        self._list.setIconSize(QSize(36, 36))
        self._preview = QLabel()
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setFixedSize(220, 220)
        self._status = QLabel()
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        self._button = QPushButton()
        self._button.clicked.connect(self._apply_selection)
        self._list.currentItemChanged.connect(self._update_preview)
        details = QVBoxLayout()
        details.addWidget(self._preview, alignment=Qt.AlignmentFlag.AlignHCenter)
        details.addWidget(self._button)
        details.addWidget(self._status)
        details.addStretch()
        layout = QHBoxLayout(self)
        layout.addWidget(self._list, 1)
        layout.addLayout(details, 1)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        selected = self._selection() or self._current()
        current = self._current()
        self._list.clear()
        self._images.clear()
        self._button.setText(t("settings.skin.apply"))
        selected_row = 0
        for row, path in enumerate(discover_models()):
            image = QPixmap()
            for filename in ("preview.png", "icon.png"):
                if image.load(str(path.with_name(filename))):
                    break
            self._images[path] = image
            name = path.name.removesuffix(".model3.json")
            if path == current:
                name = f"{name} ({t('settings.skin.current')})"
            item = QListWidgetItem(QIcon(image), name)
            item.setToolTip(model_id(path))
            item.setData(Qt.ItemDataRole.UserRole, path)
            self._list.addItem(item)
            if path == selected:
                selected_row = row
        self._list.setCurrentRow(selected_row)
        self._update_preview()

    def _selection(self) -> Path | None:
        item = self._list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _update_preview(self) -> None:
        path = self._selection()
        image = self._images.get(path)
        if image is None or image.isNull():
            self._preview.setText(t("settings.skin.no_preview" if path else "settings.skin.empty"))
        else:
            self._preview.setPixmap(
                image.scaled(
                    self._preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        self._status.clear()
        self._button.setEnabled(
            self._apply is not None and path is not None and path != self._current()
        )

    def _apply_selection(self) -> None:
        path = self._selection()
        if path is None or self._apply is None:
            return
        try:
            self._apply(path)
        except Exception as error:
            self._status.setText(t("settings.skin.failed") + "\n" + str(error))
            return
        self.refresh()
