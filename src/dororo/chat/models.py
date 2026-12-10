"""Provider-neutral chat request and response data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ChatRole = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    """A single text message in the current in-memory chat context."""

    role: ChatRole
    content: str


@dataclass(frozen=True)
class ChatRequest:
    """Provider-neutral chat completion request."""

    provider: str
    base_url: str
    api_key: str
    model: str
    messages: list[ChatMessage]
    stream: bool
    reasoning: bool
    temperature: float
    top_p: float
    reasoning_effort: str
    max_tokens: int
