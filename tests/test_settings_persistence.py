"""Focused tests for JSON-backed settings and secret separation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dororo.i18n import t
from dororo.settings.controller import SettingsController
from dororo.settings.schema import DEFAULT_DORO_ROLE_ID, DEFAULT_GLM_PROFILE_ID, AppSettings
from dororo.settings.store import SettingsStore


class FakeSecretStore:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.deleted: list[str] = []

    def get_secret(self, key: str) -> str:
        return self.values.get(key, "")

    def set_secret(self, key: str, value: str) -> None:
        if value:
            self.values[key] = value
        else:
            self.delete_secret(key)

    def delete_secret(self, key: str) -> None:
        self.deleted.append(key)
        self.values.pop(key, None)


class SettingsPersistenceTests(unittest.TestCase):
    def test_show_dock_icon_defaults_to_true_for_new_and_legacy_settings(self) -> None:
        self.assertTrue(AppSettings().window.show_dock_icon)
        self.assertTrue(AppSettings.from_dict({"window": {}}).window.show_dock_icon)

    def test_show_dock_icon_round_trips_through_controller_and_store(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            controller = SettingsController(SettingsStore(config_dir), FakeSecretStore())
            observed = []
            controller.show_dock_icon_changed.connect(observed.append)
            controller.emit_initial_state()

            with (
                patch("dororo.settings.controller.sys.platform", "darwin"),
                patch("dororo.settings.controller.set_dock_icon_visible", return_value=True),
            ):
                controller.set_show_dock_icon(False)

            reloaded = SettingsStore(config_dir)
            reloaded.load()
            self.assertFalse(reloaded.settings.window.show_dock_icon)
            self.assertEqual(observed, [True, False])

    def test_show_dock_icon_invalid_values_use_default(self) -> None:
        for value in (None, 0, 1, "false", [], {}):
            with self.subTest(value=value):
                settings = AppSettings.from_dict({"window": {"show_dock_icon": value}})
                self.assertTrue(settings.window.show_dock_icon)

    def test_show_dock_icon_failure_uses_actual_policy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            controller = SettingsController(SettingsStore(config_dir), FakeSecretStore())
            observed = []
            controller.show_dock_icon_changed.connect(observed.append)

            with (
                patch("dororo.settings.controller.sys.platform", "darwin"),
                patch("dororo.settings.controller.set_dock_icon_visible", return_value=False),
                patch("dororo.settings.controller.dock_icon_visible", return_value=False),
            ):
                controller.set_show_dock_icon(True)

            reloaded = SettingsStore(config_dir)
            reloaded.load()
            self.assertFalse(reloaded.settings.window.show_dock_icon)
            self.assertEqual(observed, [False])

    def test_controller_persists_settings_libraries_and_keeps_api_key_secret(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            secrets = FakeSecretStore()
            controller = SettingsController(SettingsStore(config_dir), secrets)

            controller.set_pet_scale(145)
            controller.set_random_wander(True)
            controller.set_wander_style("playful")
            role_id = controller.create_role()
            controller.update_role(
                role_id,
                name="日常陪伴",
                summary="轻松聊天",
                system_prompt="保持温和、简短。",
            )
            controller.set_active_role(role_id)
            profile_id = controller.create_chat_profile()
            controller.update_chat_profile(
                profile_id,
                name="本地模型",
                provider="OpenAI Compatible",
                base_url="http://127.0.0.1:11434/v1",
                model="qwen",
                api_key="secret-token",
                stream=False,
                reasoning=True,
                temperature=1.2,
                top_p=0.85,
                reasoning_effort="xhigh",
                max_tokens=4096,
                context_count=12,
            )
            controller.set_active_chat_profile(profile_id)

            settings_json = json.loads((config_dir / "settings.json").read_text())
            roles_json = json.loads((config_dir / "roles.json").read_text())
            profiles_json = json.loads((config_dir / "chat_profiles.json").read_text())

            self.assertEqual(settings_json["window"]["scale_percent"], 145)
            self.assertTrue(settings_json["interaction"]["random_wander"])
            self.assertEqual(settings_json["interaction"]["wander_style"], "playful")
            self.assertEqual(settings_json["chat"]["active_role_id"], role_id)
            self.assertEqual(settings_json["chat"]["active_profile_id"], profile_id)
            saved_role = next(role for role in roles_json["roles"] if role["id"] == role_id)
            saved_profile = next(
                profile for profile in profiles_json["profiles"] if profile["id"] == profile_id
            )
            self.assertEqual(saved_role["name"], "日常陪伴")
            self.assertEqual(saved_profile["model"], "qwen")
            self.assertEqual(saved_profile["top_p"], 0.85)
            self.assertEqual(saved_profile["reasoning_effort"], "xhigh")
            self.assertTrue(saved_profile["reasoning"])
            self.assertNotIn("thinking_budget_tokens", saved_profile)
            self.assertNotIn("api_key", saved_profile)
            self.assertEqual(
                secrets.values[saved_profile["api_key_ref"]],
                "secret-token",
            )

            reloaded = SettingsStore(config_dir)
            reloaded.load()

            self.assertEqual(reloaded.settings.window.scale_percent, 145)
            self.assertEqual(
                next(role for role in reloaded.roles if role.id == role_id).system_prompt,
                "保持温和、简短。",
            )
            self.assertEqual(
                next(
                    profile for profile in reloaded.chat_profiles if profile.id == profile_id
                ).context_count,
                12,
            )
            self.assertEqual(reloaded.settings.interaction.wander_style, "playful")

    def test_deleting_profile_clears_active_selection_and_secret(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            secrets = FakeSecretStore()
            controller = SettingsController(SettingsStore(Path(directory)), secrets)
            profile_id = controller.create_chat_profile()
            controller.update_chat_profile(profile_id, api_key="secret-token")
            api_key_ref = next(
                profile for profile in controller.store.chat_profiles if profile.id == profile_id
            ).api_key_ref
            controller.set_active_chat_profile(profile_id)

            controller.delete_chat_profile(profile_id)

            self.assertIsNone(controller.settings.chat.active_profile_id)
            self.assertIn(api_key_ref, secrets.deleted)
            self.assertNotIn(profile_id, {profile.id for profile in controller.store.chat_profiles})

    def test_pet_scale_allows_thirty_percent_minimum(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            controller = SettingsController(SettingsStore(Path(directory)), FakeSecretStore())

            controller.set_pet_scale(1)

            self.assertEqual(controller.settings.window.scale_percent, 30)

    def test_first_load_seeds_legacy_godot_chat_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory))
            store.load()

            self.assertEqual(store.settings.chat.active_role_id, DEFAULT_DORO_ROLE_ID)
            self.assertEqual(
                store.settings.chat.active_profile_id,
                DEFAULT_GLM_PROFILE_ID,
            )
            self.assertEqual(store.roles[0].name, "Doro")
            self.assertIn("姓名：Doro", store.roles[0].system_prompt)
            self.assertEqual(
                store.chat_profiles[0].base_url,
                "https://open.bigmodel.cn/api/paas/v4",
            )
            self.assertEqual(store.chat_profiles[0].model, "glm-4.5-flash")
            self.assertEqual(store.chat_profiles[0].provider, "OpenAI Compatible")
            self.assertTrue(store.chat_profiles[0].stream)
            self.assertEqual(store.chat_profiles[0].temperature, 0.8)
            self.assertEqual(store.chat_profiles[0].top_p, 1.0)
            self.assertEqual(store.chat_profiles[0].reasoning_effort, "none")
            self.assertFalse(store.chat_profiles[0].reasoning)
            self.assertEqual(store.chat_profiles[0].max_tokens, 100)
            self.assertEqual(store.chat_profiles[0].context_count, 50)
            self.assertTrue((Path(directory) / "settings.json").exists())
            self.assertTrue((Path(directory) / "roles.json").exists())
            self.assertTrue((Path(directory) / "chat_profiles.json").exists())

    def test_legacy_provider_names_are_migrated_to_protocol_labels(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            (config_dir / "chat_profiles.json").write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "id": "legacy",
                                "name": "旧配置",
                                "provider": "Anthropic 兼容",
                                "base_url": "https://api.example.com/anthropic",
                                "model": "claude",
                                "api_key_ref": "secret",
                                "stream": True,
                                "reasoning": False,
                                "temperature": 0.7,
                                "max_tokens": 100,
                                "context_count": 10,
                                "created_at": "2026-01-01T00:00:00+00:00",
                                "updated_at": "2026-01-01T00:00:00+00:00",
                            }
                        ],
                        "schema_version": 1,
                    }
                ),
                encoding="utf-8",
            )

            store = SettingsStore(config_dir)
            store.load()

            self.assertEqual(store.chat_profiles[0].provider, "Anthropic Message")

    def test_show_on_all_spaces_persists(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            controller = SettingsController(SettingsStore(config_dir), FakeSecretStore())

            controller.set_show_on_all_spaces(False)

            settings_json = json.loads((config_dir / "settings.json").read_text())
            self.assertFalse(settings_json["window"]["show_on_all_spaces"])

            reloaded = SettingsStore(config_dir)
            reloaded.load()
            self.assertFalse(reloaded.settings.window.show_on_all_spaces)

    def test_invalid_wander_style_falls_back_to_lively(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            (config_dir / "settings.json").write_text(
                json.dumps({"interaction": {"wander_style": "extreme"}}),
                encoding="utf-8",
            )

            store = SettingsStore(config_dir)
            store.load()

            self.assertEqual(store.settings.interaction.wander_style, "lively")

    def test_language_setting_updates_runtime_translations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            controller = SettingsController(SettingsStore(Path(directory)), FakeSecretStore())

            controller.set_language("en_US")

            self.assertEqual(t("toolbar.settings"), "Settings")

            controller.set_language("zh_CN")

            self.assertEqual(t("toolbar.settings"), "设置")


if __name__ == "__main__":
    unittest.main()
