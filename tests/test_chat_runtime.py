"""Focused tests for chat context and provider-neutral request conversion."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_settings_persistence import FakeSecretStore

from dororo.chat.client import ChatProviderClient
from dororo.chat.context import ChatContext
from dororo.chat.models import ChatMessage, ChatRequest
from dororo.chat.runtime import ChatRuntime
from dororo.settings.controller import SettingsController
from dororo.settings.store import SettingsStore


class ChatRuntimeTests(unittest.TestCase):
    def test_context_keeps_recent_messages_without_system_prompt(self) -> None:
        context = ChatContext()
        context.add_user("one")
        context.add_assistant("two")
        context.add_user("three")

        self.assertEqual(
            context.recent_messages(2),
            [
                ChatMessage("assistant", "two"),
                ChatMessage("user", "three"),
            ],
        )

    def test_runtime_builds_system_prompt_and_trimmed_context(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            controller = SettingsController(
                SettingsStore(Path(directory)),
                FakeSecretStore(),
            )
            runtime = ChatRuntime(controller)
            runtime._context.add_user("first")
            runtime._context.add_assistant("second")
            runtime._context.add_user("third")

            messages = runtime._build_messages(2)

            self.assertEqual(messages[0].role, "system")
            self.assertIn("姓名：Doro", messages[0].content)
            self.assertEqual(
                messages[1:],
                [
                    ChatMessage("assistant", "second"),
                    ChatMessage("user", "third"),
                ],
            )

    def test_local_base_url_can_use_empty_api_key(self) -> None:
        self.assertTrue(ChatRuntime._is_local_base_url("http://127.0.0.1:11434/v1"))
        self.assertTrue(ChatRuntime._is_local_base_url("http://localhost:1234/v1"))
        self.assertFalse(ChatRuntime._is_local_base_url("https://open.bigmodel.cn/api/paas/v4"))


class ChatProviderClientTests(unittest.TestCase):
    def test_anthropic_conversion_extracts_system_prompt(self) -> None:
        system, messages = ChatProviderClient._messages_to_anthropic(
            [
                ChatMessage("system", "role"),
                ChatMessage("user", "hello"),
                ChatMessage("assistant", "hi"),
            ]
        )

        self.assertEqual(system, "role")
        self.assertEqual(
            messages,
            [
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "hi"},
            ],
        )

    def test_standard_sampling_and_reasoning_payloads(self) -> None:
        request = ChatRequest(
            provider="OpenAI Compatible",
            base_url="https://example.com/v1",
            api_key="secret",
            model="model",
            messages=[ChatMessage("user", "hello")],
            stream=True,
            reasoning=True,
            temperature=0.7,
            top_p=0.9,
            reasoning_effort="xhigh",
            max_tokens=100,
        )

        openai_payload = ChatProviderClient._openai_compatible_payload(request)
        self.assertEqual(openai_payload["top_p"], 0.9)
        self.assertEqual(openai_payload["reasoning_effort"], "xhigh")
        self.assertNotIn("extra_body", openai_payload)

        response_payload = ChatProviderClient._openai_response_payload(request)
        self.assertEqual(response_payload["top_p"], 0.9)
        self.assertEqual(response_payload["reasoning"], {"effort": "xhigh"})

        anthropic_payload = ChatProviderClient._anthropic_payload(request)
        self.assertEqual(anthropic_payload["top_p"], 0.9)
        self.assertEqual(
            anthropic_payload["thinking"],
            {"type": "enabled", "budget_tokens": 16384},
        )
        self.assertEqual(anthropic_payload["max_tokens"], 16385)

    def test_none_reasoning_does_not_emit_reasoning_payload(self) -> None:
        request = ChatRequest(
            provider="OpenAI Compatible",
            base_url="https://example.com/v1",
            api_key="secret",
            model="model",
            messages=[ChatMessage("user", "hello")],
            stream=True,
            reasoning=False,
            temperature=0.7,
            top_p=1.0,
            reasoning_effort="none",
            max_tokens=100,
        )

        self.assertNotIn(
            "reasoning_effort",
            ChatProviderClient._openai_compatible_payload(request),
        )
        self.assertNotIn(
            "reasoning",
            ChatProviderClient._openai_response_payload(request),
        )
        self.assertNotIn("thinking", ChatProviderClient._anthropic_payload(request))

    def test_provider_base_url_accepts_full_endpoint(self) -> None:
        self.assertEqual(
            ChatProviderClient._normalize_openai_base_url(
                "https://open.bigmodel.cn/api/paas/v4/chat/completions"
            ),
            "https://open.bigmodel.cn/api/paas/v4",
        )
        self.assertEqual(
            ChatProviderClient._normalize_openai_base_url(
                "https://api.openai.com/v1/chat/completions/"
            ),
            "https://api.openai.com/v1",
        )
        self.assertEqual(
            ChatProviderClient._normalize_anthropic_base_url(
                "https://api.moonshot.cn/anthropic/v1/messages"
            ),
            "https://api.moonshot.cn/anthropic",
        )
        self.assertEqual(
            ChatProviderClient._normalize_openai_response_base_url(
                "https://api.openai.com/v1/responses/"
            ),
            "https://api.openai.com/v1",
        )

    def test_openai_response_conversion_extracts_instructions(self) -> None:
        instructions, input_messages = ChatProviderClient._messages_to_openai_response_input(
            [
                ChatMessage("system", "role"),
                ChatMessage("user", "hello"),
                ChatMessage("assistant", "hi"),
            ]
        )

        self.assertEqual(instructions, "role")
        self.assertEqual(
            input_messages,
            [
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "hi"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
