"""Asynchronous chat-provider connection testing."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QWidget

from dororo.chat.client import ChatProviderClient, ChatProviderError
from dororo.chat.models import ChatRequest
from dororo.i18n import t


class ChatConnectionTestWorker(QThread):
    """Run a minimal provider request without blocking the settings window."""

    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, request: ChatRequest, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._request = request

    def run(self) -> None:
        try:
            text = "".join(ChatProviderClient().stream_chat(self._request)).strip()
            self.succeeded.emit(text or t("settings.chat_model.success"))
        except ChatProviderError as error:
            self.failed.emit(str(error))
        except Exception as error:
            self.failed.emit(t("settings.chat_model.failed_detail").format(error=error))
