"""Chat-profile persistence, validation, and secret management."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import uuid4

from dororo.chat.constants import ChatProfileConstants
from dororo.settings.schema import (
    ChatProfile,
    chat_provider_value,
    reasoning_effort_value,
    utc_now_iso,
)
from dororo.settings.secrets import SecretStore
from dororo.settings.store import SettingsStore


class ChatProfileLibrary:
    """Manage chat profiles without depending on Qt or UI state."""

    def __init__(self, store: SettingsStore, secrets: SecretStore) -> None:
        self._store = store
        self._secrets = secrets

    def for_ui(self) -> list[dict[str, object]]:
        return [
            {
                **profile.to_dict(),
                "api_key": self.api_key(profile),
            }
            for profile in self._store.chat_profiles
        ]

    def find(self, profile_id: str | None) -> ChatProfile | None:
        return next(
            (profile for profile in self._store.chat_profiles if profile.id == profile_id),
            None,
        )

    def api_key(self, profile: ChatProfile) -> str:
        return self._secrets.get_secret(profile.api_key_ref)

    def create(self) -> ChatProfile:
        profile = ChatProfile.create(str(uuid4()))
        self._store.chat_profiles.append(profile)
        self._store.save_chat_profiles()
        return profile

    def duplicate(self, profile_id: str) -> ChatProfile | None:
        profile = self.find(profile_id)
        if profile is None:
            return None
        now = utc_now_iso()
        duplicate_id = str(uuid4())
        duplicate = replace(
            profile,
            id=duplicate_id,
            name=f"{profile.name} 副本",
            api_key_ref=f"dororo:chat-profile:{duplicate_id}",
            created_at=now,
            updated_at=now,
        )
        source_secret = self.api_key(profile)
        if source_secret:
            self._secrets.set_secret(duplicate.api_key_ref, source_secret)
        self._store.chat_profiles.append(duplicate)
        self._store.save_chat_profiles()
        return duplicate

    def update(self, profile_id: str, **updates: Any) -> bool:
        profile = self.find(profile_id)
        if profile is None:
            return False
        changed = False
        for key in (
            "name",
            "provider",
            "base_url",
            "model",
            "stream",
            "reasoning",
            "temperature",
            "top_p",
            "reasoning_effort",
            "max_tokens",
            "context_count",
        ):
            if key not in updates:
                continue
            value = self._normalize_update(key, updates[key])
            if getattr(profile, key) != value:
                setattr(profile, key, value)
                changed = True
            if key == "reasoning" and "reasoning_effort" not in updates:
                effort = "medium" if value else "none"
                if profile.reasoning_effort != effort:
                    profile.reasoning_effort = effort
                    changed = True
            if key == "reasoning_effort":
                reasoning_enabled = value != "none"
                if profile.reasoning != reasoning_enabled:
                    profile.reasoning = reasoning_enabled
                    changed = True

        if "api_key" in updates:
            self._secrets.set_secret(profile.api_key_ref, str(updates["api_key"]))
        if changed:
            profile.updated_at = utc_now_iso()
            self._store.save_chat_profiles()
        return changed

    def delete(self, profile_id: str) -> bool:
        profile = self.find(profile_id)
        if profile is None:
            return False
        self._secrets.delete_secret(profile.api_key_ref)
        self._store.chat_profiles.remove(profile)
        self._store.save_chat_profiles()
        return True

    def delete_all_secrets(self) -> None:
        for profile in self._store.chat_profiles:
            self._secrets.delete_secret(profile.api_key_ref)

    @staticmethod
    def _normalize_update(key: str, value: Any) -> object:
        if key == "temperature":
            return max(
                ChatProfileConstants.TEMPERATURE_MIN,
                min(ChatProfileConstants.TEMPERATURE_MAX, float(value)),
            )
        if key == "top_p":
            return max(
                ChatProfileConstants.TOP_P_MIN,
                min(ChatProfileConstants.TOP_P_MAX, float(value)),
            )
        if key == "max_tokens":
            return max(
                ChatProfileConstants.MAX_TOKENS_MIN,
                min(ChatProfileConstants.MAX_TOKENS_MAX, int(value)),
            )
        if key == "context_count":
            return max(
                ChatProfileConstants.CONTEXT_COUNT_MIN,
                min(ChatProfileConstants.CONTEXT_COUNT_MAX, int(value)),
            )
        if key in {"stream", "reasoning"}:
            return bool(value)
        if key == "provider":
            return chat_provider_value(value)
        if key == "reasoning_effort":
            return reasoning_effort_value(value)
        return str(value)
