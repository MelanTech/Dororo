"""Thin provider adapters for OpenAI-compatible and Anthropic chat APIs."""

from __future__ import annotations

from typing import Iterator

from dororo.chat.constants import ChatClientConstants
from dororo.chat.models import ChatMessage, ChatRequest


class ChatProviderError(RuntimeError):
    """Raised when a chat provider cannot complete a request."""


class ChatProviderClient:
    """Provider-neutral streaming interface."""

    def stream_chat(self, request: ChatRequest) -> Iterator[str]:
        """Yield visible assistant text chunks."""
        provider = request.provider.casefold()
        if "anthropic" in provider or "claude" in provider:
            yield from self._stream_anthropic(request)
            return
        if "response" in provider:
            yield from self._stream_openai_response(request)
            return
        yield from self._stream_openai_compatible(request)

    def _stream_openai_compatible(self, request: ChatRequest) -> Iterator[str]:
        try:
            from openai import OpenAI
        except Exception as error:
            raise ChatProviderError("缺少 openai 依赖，请先安装项目依赖。") from error

        kwargs = {
            "api_key": request.api_key or "EMPTY",
            "max_retries": ChatClientConstants.MAX_RETRIES,
            "timeout": ChatClientConstants.REQUEST_TIMEOUT_SECONDS,
        }
        if request.base_url:
            kwargs["base_url"] = self._normalize_openai_base_url(request.base_url)
        client = OpenAI(**kwargs)

        payload = self._openai_compatible_payload(request)

        try:
            response = client.chat.completions.create(**payload)
            if request.stream:
                for chunk in response:
                    if not getattr(chunk, "choices", None):
                        continue
                    delta = chunk.choices[0].delta
                    content = getattr(delta, "content", None)
                    if content:
                        yield content
                return

            message = response.choices[0].message
            content = getattr(message, "content", None)
            if content:
                yield content
        except Exception as error:
            raise ChatProviderError(str(error)) from error

    def _stream_openai_response(self, request: ChatRequest) -> Iterator[str]:
        try:
            from openai import OpenAI
        except Exception as error:
            raise ChatProviderError("缺少 openai 依赖，请先安装项目依赖。") from error

        kwargs = {
            "api_key": request.api_key or "EMPTY",
            "max_retries": ChatClientConstants.MAX_RETRIES,
            "timeout": ChatClientConstants.REQUEST_TIMEOUT_SECONDS,
        }
        if request.base_url:
            kwargs["base_url"] = self._normalize_openai_response_base_url(request.base_url)
        client = OpenAI(**kwargs)

        payload = self._openai_response_payload(request)

        try:
            response = client.responses.create(**payload)
            if request.stream:
                for event in response:
                    if getattr(event, "type", "") == "response.output_text.delta":
                        delta = getattr(event, "delta", "")
                        if delta:
                            yield delta
                return

            output_text = getattr(response, "output_text", "")
            if output_text:
                yield output_text
                return

            for item in getattr(response, "output", []):
                for content in getattr(item, "content", []):
                    if getattr(content, "type", "") == "output_text":
                        text = getattr(content, "text", "")
                        if text:
                            yield text
        except Exception as error:
            raise ChatProviderError(str(error)) from error

    def _stream_anthropic(self, request: ChatRequest) -> Iterator[str]:
        try:
            from anthropic import Anthropic
        except Exception as error:
            raise ChatProviderError("缺少 anthropic 依赖，请先安装项目依赖。") from error

        kwargs = {
            "api_key": request.api_key or "EMPTY",
            "max_retries": ChatClientConstants.MAX_RETRIES,
            "timeout": ChatClientConstants.REQUEST_TIMEOUT_SECONDS,
        }
        if request.base_url:
            kwargs["base_url"] = self._normalize_anthropic_base_url(request.base_url)
        client = Anthropic(**kwargs)

        payload = self._anthropic_payload(request)

        try:
            if request.stream:
                with client.messages.stream(**payload) as stream:
                    for event in stream:
                        if getattr(event, "type", "") != "content_block_delta":
                            continue
                        delta = getattr(event, "delta", None)
                        text = getattr(delta, "text", None)
                        if text:
                            yield text
                return

            message = client.messages.create(**payload)
            for block in getattr(message, "content", []):
                if getattr(block, "type", "") == "text":
                    text = getattr(block, "text", "")
                    if text:
                        yield text
        except Exception as error:
            raise ChatProviderError(str(error)) from error

    @staticmethod
    def _message_to_openai(message: ChatMessage) -> dict[str, str]:
        return {"role": message.role, "content": message.content}

    @staticmethod
    def _openai_compatible_payload(request: ChatRequest) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": request.model,
            "messages": [
                ChatProviderClient._message_to_openai(message) for message in request.messages
            ],
            "stream": request.stream,
            "temperature": request.temperature,
            "top_p": request.top_p,
            "max_tokens": request.max_tokens,
        }
        if request.reasoning:
            payload["reasoning_effort"] = request.reasoning_effort
        return payload

    @staticmethod
    def _openai_response_payload(request: ChatRequest) -> dict[str, object]:
        instructions, input_messages = ChatProviderClient._messages_to_openai_response_input(
            request.messages
        )
        payload: dict[str, object] = {
            "model": request.model,
            "input": input_messages,
            "stream": request.stream,
            "temperature": request.temperature,
            "top_p": request.top_p,
            "max_output_tokens": request.max_tokens,
        }
        if instructions:
            payload["instructions"] = instructions
        if request.reasoning:
            payload["reasoning"] = {"effort": request.reasoning_effort}
        return payload

    @staticmethod
    def _anthropic_payload(request: ChatRequest) -> dict[str, object]:
        system, messages = ChatProviderClient._messages_to_anthropic(request.messages)
        payload: dict[str, object] = {
            "model": request.model,
            "messages": messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "top_p": request.top_p,
        }
        if system:
            payload["system"] = system
        if request.reasoning:
            thinking_budget = ChatProviderClient._anthropic_thinking_budget(
                request.reasoning_effort
            )
            if payload["max_tokens"] <= thinking_budget:
                payload["max_tokens"] = thinking_budget + 1
            payload["thinking"] = {
                "type": "enabled",
                "budget_tokens": thinking_budget,
            }
        return payload

    @staticmethod
    def _anthropic_thinking_budget(reasoning_effort: str) -> int:
        budgets = ChatClientConstants.THINKING_BUDGETS
        return budgets.get(
            reasoning_effort,
            budgets[ChatClientConstants.DEFAULT_THINKING_EFFORT],
        )

    @staticmethod
    def _normalize_openai_base_url(base_url: str) -> str:
        """Accept either an SDK base URL or a full chat completions endpoint."""
        normalized = base_url.strip().rstrip("/")
        suffix = "/chat/completions"
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)]
        return normalized.rstrip("/")

    @staticmethod
    def _normalize_openai_response_base_url(base_url: str) -> str:
        """Accept either an SDK base URL or a full Responses endpoint."""
        normalized = base_url.strip().rstrip("/")
        suffix = "/responses"
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)]
        return normalized.rstrip("/")

    @staticmethod
    def _normalize_anthropic_base_url(base_url: str) -> str:
        """Accept either an Anthropic SDK base URL or a full messages endpoint."""
        normalized = base_url.strip().rstrip("/")
        suffix = "/v1/messages"
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)]
        return normalized.rstrip("/")

    @staticmethod
    def _messages_to_anthropic(
        messages: list[ChatMessage],
    ) -> tuple[str | None, list[dict[str, str]]]:
        system_parts: list[str] = []
        converted: list[dict[str, str]] = []
        for message in messages:
            if message.role == "system":
                system_parts.append(message.content)
                continue
            converted.append({"role": message.role, "content": message.content})
        return "\n\n".join(system_parts) or None, converted

    @staticmethod
    def _messages_to_openai_response_input(
        messages: list[ChatMessage],
    ) -> tuple[str | None, list[dict[str, str]]]:
        instructions: list[str] = []
        converted: list[dict[str, str]] = []
        for message in messages:
            if message.role == "system":
                instructions.append(message.content)
                continue
            converted.append({"role": message.role, "content": message.content})
        return "\n\n".join(instructions) or None, converted
