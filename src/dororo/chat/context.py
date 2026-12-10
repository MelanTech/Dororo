"""Small in-memory chat context for desktop-pet quick replies."""

from __future__ import annotations

from dororo.chat.models import ChatMessage


class ChatContext:
    """Keep recent user/assistant messages; system prompts are supplied separately."""

    def __init__(self) -> None:
        self._messages: list[ChatMessage] = []

    @property
    def messages(self) -> list[ChatMessage]:
        return list(self._messages)

    def clear(self) -> None:
        self._messages.clear()

    def add_user(self, content: str) -> None:
        self._messages.append(ChatMessage("user", content))

    def add_assistant(self, content: str) -> None:
        if content:
            self._messages.append(ChatMessage("assistant", content))

    def recent_messages(self, max_count: int) -> list[ChatMessage]:
        max_count = max(1, int(max_count))
        return self._messages[-max_count:]
