"""JSON-backed settings persistence."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from dororo.settings.schema import SCHEMA_VERSION, AppSettings, ChatProfile, Role


class SettingsStore:
    """Persist application settings and editable libraries as JSON files."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = config_dir or self.default_config_dir()
        self.backup_dir = self.config_dir / "backups"
        self.log_dir = self.config_dir / "logs"
        self.settings_path = self.config_dir / "settings.json"
        self.roles_path = self.config_dir / "roles.json"
        self.chat_profiles_path = self.config_dir / "chat_profiles.json"

        self.settings = AppSettings()
        self.roles: list[Role] = []
        self.chat_profiles: list[ChatProfile] = []

    @staticmethod
    def default_config_dir() -> Path:
        """Return the OS-specific user configuration directory."""
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "Dororo"
        if sys.platform == "win32":
            appdata = os.environ.get("APPDATA")
            if appdata:
                return Path(appdata) / "Dororo"
        return Path.home() / ".config" / "Dororo"

    def load(self) -> None:
        """Load every persisted document, falling back to defaults."""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        roles_file_exists = self.roles_path.exists()
        chat_profiles_file_exists = self.chat_profiles_path.exists()
        self.settings = AppSettings.from_dict(self._read_json(self.settings_path))
        self.roles = [
            role
            for role in (
                Role.from_dict(item)
                for item in self._read_json(self.roles_path).get("roles", [])
                if isinstance(item, dict)
            )
            if role is not None
        ]
        self.chat_profiles = [
            profile
            for profile in (
                ChatProfile.from_dict(item)
                for item in self._read_json(self.chat_profiles_path).get("profiles", [])
                if isinstance(item, dict)
            )
            if profile is not None
        ]
        seeded_defaults = False
        if not roles_file_exists:
            self.roles = [Role.create_default_doro()]
            seeded_defaults = True
        if not chat_profiles_file_exists:
            self.chat_profiles = [ChatProfile.create_default_glm()]
            seeded_defaults = True
        if self.settings.chat.active_role_id is None and self.roles:
            self.settings.chat.active_role_id = self.roles[0].id
            seeded_defaults = True
        if self.settings.chat.active_profile_id is None and self.chat_profiles:
            self.settings.chat.active_profile_id = self.chat_profiles[0].id
            seeded_defaults = True
        self._repair_active_ids()
        if seeded_defaults:
            self.save_all()

    def save_settings(self) -> None:
        """Persist the global settings document."""
        self._write_json(self.settings_path, self.settings.to_dict())

    def save_roles(self) -> None:
        """Persist the role library."""
        self._repair_active_ids()
        self._write_json(
            self.roles_path,
            {
                "schema_version": SCHEMA_VERSION,
                "roles": [role.to_dict() for role in self.roles],
            },
        )
        self.save_settings()

    def save_chat_profiles(self) -> None:
        """Persist the chat model profile library."""
        self._repair_active_ids()
        self._write_json(
            self.chat_profiles_path,
            {
                "schema_version": SCHEMA_VERSION,
                "profiles": [profile.to_dict() for profile in self.chat_profiles],
            },
        )
        self.save_settings()

    def save_all(self) -> None:
        """Persist every settings file."""
        self.save_settings()
        self.save_roles()
        self.save_chat_profiles()

    def reset(self) -> None:
        """Reset all persisted settings and editable libraries."""
        self.settings = AppSettings()
        self.roles = []
        self.chat_profiles = []
        self.save_all()

    def _repair_active_ids(self) -> None:
        role_ids = {role.id for role in self.roles}
        profile_ids = {profile.id for profile in self.chat_profiles}
        if self.settings.chat.active_role_id not in role_ids:
            self.settings.chat.active_role_id = None
        if self.settings.chat.active_profile_id not in profile_ids:
            self.settings.chat.active_profile_id = None

    def _read_json(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            with path.open("r", encoding="utf-8") as file:
                data = json.load(file)
            return data if isinstance(data, dict) else {}
        except Exception:
            invalid_path = path.with_suffix(path.suffix + ".invalid")
            try:
                path.replace(invalid_path)
            except Exception:
                pass
            return {}

    def _write_json(self, path: Path, data: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        if path.exists():
            backup = self.backup_dir / f"{path.name}.bak"
            try:
                backup.write_bytes(path.read_bytes())
            except Exception:
                pass

        temporary_path = path.with_suffix(path.suffix + ".tmp")
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2, sort_keys=True)
            file.write("\n")
        os.replace(temporary_path, path)
