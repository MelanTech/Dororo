"""Qt-facing chat runtime for the desktop-pet quick reply bubble."""

from __future__ import annotations

from threading import Event
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QThread, Signal

from dororo.chat.client import ChatProviderClient, ChatProviderError
from dororo.chat.constants import ChatClientConstants
from dororo.chat.context import ChatContext
from dororo.chat.models import ChatMessage, ChatRequest
from dororo.settings.controller import SettingsController


class _ChatWorker(QThread):
    """Run blocking provider SDK calls away from the Qt UI thread."""

    delta_received = Signal(str)
    finished_with_text = Signal(str)
    failed = Signal(str)

    def __init__(self, request: ChatRequest, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._request = request
        self._cancelled = Event()

    def cancel(self) -> None:
        self._cancelled.set()

    def run(self) -> None:
        final_text = ""
        client = ChatProviderClient()
        try:
            for delta in client.stream_chat(self._request):
                if self._cancelled.is_set():
                    return
                final_text += delta
                self.delta_received.emit(delta)
            if not self._cancelled.is_set():
                self.finished_with_text.emit(final_text)
        except ChatProviderError as error:
            if not self._cancelled.is_set():
                self.failed.emit(str(error))
        except Exception as error:
            if not self._cancelled.is_set():
                self.failed.emit(f"聊天请求失败：{error}")


class ChatRuntime(QObject):
    """Own the quick-chat context and bridge toolbar intent to provider clients."""

    response_started = Signal(str)
    response_delta = Signal(str)
    response_finished = Signal(str)
    error_received = Signal(str)
    context_cleared = Signal()
    busy_changed = Signal(bool)

    def __init__(
        self,
        settings: SettingsController,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._context = ChatContext()
        self._worker: _ChatWorker | None = None

    @property
    def is_busy(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def send_message(self, message: str) -> None:
        text = message.strip()
        if not text:
            return
        self.cancel_current_request()

        profile = self._settings.active_chat_profile()
        if profile is None:
            self.error_received.emit("请先在设置中创建并启用一个聊天模型配置。")
            return
        if not profile.model.strip():
            self.error_received.emit("当前聊天模型配置缺少模型名称。")
            return
        api_key = self._settings.chat_profile_api_key(profile)
        if not api_key and not self._is_local_base_url(profile.base_url):
            self.error_received.emit("当前聊天模型配置缺少 API Key。")
            return

        self._context.add_user(text)
        messages = self._build_messages(profile.context_count)
        request = ChatRequest(
            provider=profile.provider,
            base_url=profile.base_url,
            api_key=api_key,
            model=profile.model,
            messages=messages,
            stream=profile.stream,
            reasoning=profile.reasoning_effort != "none",
            temperature=profile.temperature,
            top_p=profile.top_p,
            reasoning_effort=profile.reasoning_effort,
            max_tokens=profile.max_tokens,
        )

        self.response_started.emit(text)
        self.busy_changed.emit(True)
        worker = _ChatWorker(request, self)
        self._worker = worker
        worker.delta_received.connect(self.response_delta)
        worker.finished_with_text.connect(self._on_response_finished)
        worker.failed.connect(self._on_response_failed)
        worker.finished.connect(self._release_worker)
        worker.start()

    def clear_context(self) -> None:
        self.cancel_current_request()
        self._context.clear()
        self.context_cleared.emit()
        self.busy_changed.emit(False)

    def cancel_current_request(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(ChatClientConstants.WORKER_CANCEL_WAIT_MS)
        self._worker = None

    def _build_messages(self, context_count: int) -> list[ChatMessage]:
        messages: list[ChatMessage] = []
        role = self._settings.active_role()
        if role is not None and role.system_prompt.strip():
            messages.append(ChatMessage("system", role.system_prompt.strip()))
        messages.extend(self._context.recent_messages(context_count))
        return messages

    @staticmethod
    def _is_local_base_url(base_url: str) -> bool:
        host = urlparse(base_url).hostname
        return host in {"localhost", "127.0.0.1", "::1"}

    def _on_response_finished(self, text: str) -> None:
        self._context.add_assistant(text)
        self.response_finished.emit(text)
        self.busy_changed.emit(False)

    def _on_response_failed(self, message: str) -> None:
        self.error_received.emit(message or "聊天请求失败。")
        self.busy_changed.emit(False)

    def _release_worker(self) -> None:
        worker = self.sender()
        if worker is self._worker:
            self._worker = None
