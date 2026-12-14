"""Settings controller that mediates UI intent, persistence, and runtime signals."""

from __future__ import annotations

import sys
from typing import Any

from PySide6.QtCore import QObject, QPoint, Signal

from dororo.core.constants import WindowConstants
from dororo.i18n import set_language as set_i18n_language
from dororo.platform.autostart import set_auto_start_enabled
from dororo.platform.dock_icon import dock_icon_visible, set_dock_icon_visible
from dororo.render.constants import DisplayConstants
from dororo.settings.chat_profiles import ChatProfileLibrary
from dororo.settings.roles import RoleLibrary
from dororo.settings.schema import (
    AppSettings,
    ChatProfile,
    Role,
    clamp_int,
)
from dororo.settings.secrets import SecretStore
from dororo.settings.store import SettingsStore


class SettingsController(QObject):
    """Single settings mutation point for widgets, tray controls, and runtime code."""

    setting_changed = Signal(str, object)
    settings_reset = Signal()
    always_on_top_changed = Signal(bool)
    show_dock_icon_changed = Signal(bool)
    show_on_all_spaces_changed = Signal(bool)
    island_width_changed = Signal(int)
    island_enabled_changed = Signal(bool)
    island_expanded_width_changed = Signal(object)
    island_screen_width_changed = Signal(int)
    mouse_follow_changed = Signal(bool)
    random_wander_changed = Signal(bool)
    file_feeding_changed = Signal(bool)
    wander_style_changed = Signal(str)
    screen_edge_dock_changed = Signal(bool)
    window_attachment_changed = Signal(bool)
    full_input_passthrough_changed = Signal(bool)
    pet_opacity_changed = Signal(int)
    pet_scale_changed = Signal(int)
    fps_limit_changed = Signal(int)
    vsync_changed = Signal(bool)
    theme_changed = Signal(str)
    language_changed = Signal(str)
    dock_scope_changed = Signal(str)
    reset_window_position_requested = Signal()
    roles_changed = Signal()
    active_role_changed = Signal(object)
    chat_profiles_changed = Signal()
    active_chat_profile_changed = Signal(object)

    def __init__(
        self,
        store: SettingsStore | None = None,
        secrets: SecretStore | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._island_screen_width = 0
        self.store = store or SettingsStore()
        self.secrets = secrets or SecretStore()
        self.store.load()
        self._roles = RoleLibrary(self.store)
        self._chat_profiles = ChatProfileLibrary(self.store, self.secrets)
        set_i18n_language(self.settings.ui.language)

    @property
    def settings(self) -> AppSettings:
        """Return the current mutable settings snapshot."""
        return self.store.settings

    def emit_initial_state(self) -> None:
        """Publish current settings to subscribers created after the controller."""
        settings = self.settings
        self.always_on_top_changed.emit(settings.window.always_on_top)
        self.show_dock_icon_changed.emit(settings.window.show_dock_icon)
        self.show_on_all_spaces_changed.emit(settings.window.show_on_all_spaces)
        self.island_width_changed.emit(settings.window.island_width_pt)
        self.island_expanded_width_changed.emit(settings.window.island_expanded_width_pt)
        self.island_enabled_changed.emit(settings.window.island_enabled)
        self.mouse_follow_changed.emit(settings.interaction.mouse_follow)
        self.random_wander_changed.emit(settings.interaction.random_wander)
        self.file_feeding_changed.emit(settings.interaction.file_feeding_enabled)
        self.wander_style_changed.emit(settings.interaction.wander_style)
        self.screen_edge_dock_changed.emit(settings.interaction.screen_edge_dock)
        self.window_attachment_changed.emit(settings.interaction.window_attachment)
        self.full_input_passthrough_changed.emit(settings.window.full_input_passthrough)
        self.pet_opacity_changed.emit(settings.window.opacity_percent)
        self.pet_scale_changed.emit(settings.window.scale_percent)
        self.fps_limit_changed.emit(settings.display.fps_limit)
        self.vsync_changed.emit(settings.display.vsync)
        self.theme_changed.emit(settings.ui.theme)
        self.language_changed.emit(settings.ui.language)
        self.dock_scope_changed.emit(settings.interaction.dock_scope)
        self.roles_changed.emit()
        self.active_role_changed.emit(settings.chat.active_role_id)
        self.chat_profiles_changed.emit()
        self.active_chat_profile_changed.emit(settings.chat.active_profile_id)

    def set_startup_auto_start(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if not set_auto_start_enabled(enabled):
            enabled = self.settings.startup_auto_start
        self._set_setting(
            "startup_auto_start",
            enabled,
            lambda value: setattr(self.settings, "startup_auto_start", value),
        )

    def set_auto_hide_fullscreen(self, enabled: bool) -> None:
        self._set_setting(
            "window.auto_hide_fullscreen",
            bool(enabled),
            lambda value: setattr(self.settings.window, "auto_hide_fullscreen", value),
        )

    def set_remember_window_state(self, enabled: bool) -> None:
        self._set_setting(
            "window.remember_window_state",
            bool(enabled),
            lambda value: setattr(self.settings.window, "remember_window_state", value),
        )

    def set_always_on_top(self, enabled: bool) -> None:
        if self.settings.window.always_on_top == enabled:
            return
        self.settings.window.always_on_top = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("window.always_on_top", enabled)
        self.always_on_top_changed.emit(enabled)

    def set_show_on_all_spaces(self, enabled: bool) -> None:
        if self.settings.window.show_on_all_spaces == enabled:
            return
        self.settings.window.show_on_all_spaces = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("window.show_on_all_spaces", enabled)
        self.show_on_all_spaces_changed.emit(enabled)

    def set_show_dock_icon(self, enabled: bool) -> None:
        """Apply the requested policy and publish the effective setting."""
        if sys.platform != "darwin":
            return
        previous = self.settings.window.show_dock_icon
        enabled = bool(enabled)
        if not set_dock_icon_visible(enabled):
            actual = dock_icon_visible()
            enabled = previous if actual is None else actual
        if previous != enabled:
            self.settings.window.show_dock_icon = enabled
            self.store.save_settings()
            self.setting_changed.emit("window.show_dock_icon", enabled)
        self.show_dock_icon_changed.emit(enabled)

    def set_mouse_follow(self, enabled: bool) -> None:
        if self.settings.interaction.mouse_follow == enabled:
            return
        self.settings.interaction.mouse_follow = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("interaction.mouse_follow", enabled)
        self.mouse_follow_changed.emit(enabled)

    def set_random_wander(self, enabled: bool) -> None:
        if self.settings.interaction.random_wander == enabled:
            return
        self.settings.interaction.random_wander = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("interaction.random_wander", enabled)
        self.random_wander_changed.emit(enabled)

    def set_file_feeding(self, enabled: bool) -> None:
        enabled = enabled is True
        if self.settings.interaction.file_feeding_enabled == enabled:
            return
        self.settings.interaction.file_feeding_enabled = enabled
        self.store.save_settings()
        self.setting_changed.emit("interaction.file_feeding_enabled", enabled)
        self.file_feeding_changed.emit(enabled)

    def set_wander_style(self, style: str) -> None:
        if style not in {"calm", "lively", "playful"}:
            style = "lively"
        if self.settings.interaction.wander_style == style:
            return
        self.settings.interaction.wander_style = style
        self.store.save_settings()
        self.setting_changed.emit("interaction.wander_style", style)
        self.wander_style_changed.emit(style)

    def set_screen_edge_dock(self, enabled: bool) -> None:
        if self.settings.interaction.screen_edge_dock == enabled:
            return
        self.settings.interaction.screen_edge_dock = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("interaction.screen_edge_dock", enabled)
        self.screen_edge_dock_changed.emit(enabled)

    def set_window_attachment(self, enabled: bool) -> None:
        if self.settings.interaction.window_attachment == enabled:
            return
        self.settings.interaction.window_attachment = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("interaction.window_attachment", enabled)
        self.window_attachment_changed.emit(enabled)

    def set_dock_scope(self, scope: str) -> None:
        if scope not in {"work_area", "screen"}:
            scope = "work_area"
        if self.settings.interaction.dock_scope == scope:
            return
        self.settings.interaction.dock_scope = scope
        self.store.save_settings()
        self.setting_changed.emit("interaction.dock_scope", scope)
        self.dock_scope_changed.emit(scope)

    def set_full_input_passthrough(self, enabled: bool) -> None:
        if self.settings.window.full_input_passthrough == enabled:
            return
        self.settings.window.full_input_passthrough = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("window.full_input_passthrough", enabled)
        self.full_input_passthrough_changed.emit(enabled)

    def set_pet_opacity(self, percent: int) -> None:
        percent = max(
            WindowConstants.MIN_OPACITY_PERCENT,
            min(WindowConstants.MAX_OPACITY_PERCENT, int(percent)),
        )
        if self.settings.window.opacity_percent == percent:
            return
        self.settings.window.opacity_percent = percent
        self.store.save_settings()
        self.setting_changed.emit("window.opacity_percent", percent)
        self.pet_opacity_changed.emit(percent)

    def set_island_width(self, width_pt: int) -> None:
        width_pt = clamp_int(
            width_pt,
            WindowConstants.MIN_ISLAND_WIDTH_PT,
            WindowConstants.MAX_ISLAND_WIDTH_PT,
            WindowConstants.DEFAULT_ISLAND_WIDTH_PT,
        )
        if self.settings.window.island_width_pt == width_pt:
            return
        self.settings.window.island_width_pt = width_pt
        self.store.save_settings()
        self.setting_changed.emit("window.island_width_pt", width_pt)
        self.island_width_changed.emit(width_pt)

    def set_island_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if self.settings.window.island_enabled == enabled:
            return
        self.settings.window.island_enabled = enabled
        self.store.save_settings()
        self.setting_changed.emit("window.island_enabled", enabled)
        self.island_enabled_changed.emit(enabled)

    @property
    def island_screen_width(self) -> int:
        return self._island_screen_width

    def set_island_screen_width(self, width_pt: int) -> None:
        if self._island_screen_width == width_pt:
            return
        self._island_screen_width = width_pt
        self.island_screen_width_changed.emit(width_pt)

    def set_island_expanded_width(self, width_pt: int) -> None:
        width_pt = max(WindowConstants.MIN_ISLAND_EXPANDED_WIDTH_PT, width_pt)
        if self.settings.window.island_expanded_width_pt == width_pt:
            return
        self.settings.window.island_expanded_width_pt = width_pt
        self.store.save_settings()
        self.setting_changed.emit("window.island_expanded_width_pt", width_pt)
        self.island_expanded_width_changed.emit(width_pt)

    def set_pet_scale(self, percent: int) -> None:
        percent = max(
            WindowConstants.MIN_SCALE_PERCENT,
            min(WindowConstants.MAX_SCALE_PERCENT, int(percent)),
        )
        if self.settings.window.scale_percent == percent:
            return
        self.settings.window.scale_percent = percent
        self.store.save_settings()
        self.setting_changed.emit("window.scale_percent", percent)
        self.pet_scale_changed.emit(percent)

    def set_last_position(self, position: QPoint) -> None:
        if not self.settings.window.remember_window_state:
            return
        value = {"x": int(position.x()), "y": int(position.y())}
        if self.settings.window.last_position == value:
            return
        self.settings.window.last_position = value
        self.store.save_settings()
        self.setting_changed.emit("window.last_position", value)

    def request_reset_window_position(self) -> None:
        self.settings.window.last_position = None
        self.store.save_settings()
        self.setting_changed.emit("window.last_position", None)
        self.reset_window_position_requested.emit()

    def set_fps_limit(self, fps: int) -> None:
        fps = max(DisplayConstants.MIN_FPS, min(DisplayConstants.MAX_FPS, int(fps)))
        if self.settings.display.fps_limit == fps:
            return
        self.settings.display.fps_limit = fps
        self.store.save_settings()
        self.setting_changed.emit("display.fps_limit", fps)
        self.fps_limit_changed.emit(fps)

    def set_vsync(self, enabled: bool) -> None:
        if self.settings.display.vsync == enabled:
            return
        self.settings.display.vsync = bool(enabled)
        self.store.save_settings()
        self.setting_changed.emit("display.vsync", enabled)
        self.vsync_changed.emit(enabled)

    def set_theme(self, theme: str) -> None:
        if theme not in {"system", "light", "dark"}:
            theme = "system"
        if self.settings.ui.theme == theme:
            return
        self.settings.ui.theme = theme
        self.store.save_settings()
        self.setting_changed.emit("ui.theme", theme)
        self.theme_changed.emit(theme)

    def set_language(self, language: str) -> None:
        if language not in {"zh_CN", "en_US"}:
            language = "zh_CN"
        if self.settings.ui.language == language:
            return
        self.settings.ui.language = language
        self.store.save_settings()
        set_i18n_language(language)
        self.setting_changed.emit("ui.language", language)
        self.language_changed.emit(language)

    def roles_for_ui(self) -> list[dict[str, str | bool]]:
        """Return role data in the shape expected by the role list widgets."""
        return self._roles.for_ui()

    def create_role(self) -> str:
        role = self._roles.create()
        self.roles_changed.emit()
        return role.id

    def duplicate_role(self, role_id: str) -> str | None:
        duplicate = self._roles.duplicate(role_id)
        if duplicate is None:
            return None
        self.roles_changed.emit()
        return duplicate.id

    def update_role(
        self,
        role_id: str,
        *,
        name: str | None = None,
        summary: str | None = None,
        system_prompt: str | None = None,
    ) -> None:
        if not self._roles.update(
            role_id,
            name=name,
            summary=summary,
            system_prompt=system_prompt,
        ):
            return
        self.roles_changed.emit()

    def delete_role(self, role_id: str) -> None:
        if self._roles.find(role_id) is None:
            return
        if self.settings.chat.active_role_id == role_id:
            self.settings.chat.active_role_id = None
            self.active_role_changed.emit(None)
        self._roles.delete(role_id)
        self.roles_changed.emit()

    def set_active_role(self, role_id: str | None) -> None:
        if role_id is not None and self._role(role_id) is None:
            role_id = None
        if self.settings.chat.active_role_id == role_id:
            return
        self.settings.chat.active_role_id = role_id
        self.store.save_settings()
        self.setting_changed.emit("chat.active_role_id", role_id)
        self.active_role_changed.emit(role_id)
        self.roles_changed.emit()

    def chat_profiles_for_ui(self) -> list[dict[str, object]]:
        """Return chat model profiles in the shape expected by the UI."""
        return self._chat_profiles.for_ui()

    def active_role(self) -> Role | None:
        """Return the currently selected role, if it still exists."""
        return self._role(self.settings.chat.active_role_id)

    def active_chat_profile(self) -> ChatProfile | None:
        """Return the currently selected chat model profile, if it still exists."""
        return self._chat_profile(self.settings.chat.active_profile_id)

    def chat_profile_api_key(self, profile: ChatProfile) -> str:
        """Read a chat profile secret from the platform keyring."""
        return self._chat_profiles.api_key(profile)

    def create_chat_profile(self) -> str:
        profile = self._chat_profiles.create()
        self.chat_profiles_changed.emit()
        return profile.id

    def duplicate_chat_profile(self, profile_id: str) -> str | None:
        duplicate = self._chat_profiles.duplicate(profile_id)
        if duplicate is None:
            return None
        self.chat_profiles_changed.emit()
        return duplicate.id

    def update_chat_profile(self, profile_id: str, **updates: Any) -> None:
        if self._chat_profiles.update(profile_id, **updates):
            self.chat_profiles_changed.emit()

    def delete_chat_profile(self, profile_id: str) -> None:
        if self._chat_profiles.find(profile_id) is None:
            return
        if self.settings.chat.active_profile_id == profile_id:
            self.settings.chat.active_profile_id = None
            self.active_chat_profile_changed.emit(None)
        self._chat_profiles.delete(profile_id)
        self.chat_profiles_changed.emit()

    def set_active_chat_profile(self, profile_id: str | None) -> None:
        if profile_id is not None and self._chat_profile(profile_id) is None:
            profile_id = None
        if self.settings.chat.active_profile_id == profile_id:
            return
        self.settings.chat.active_profile_id = profile_id
        self.store.save_settings()
        self.setting_changed.emit("chat.active_profile_id", profile_id)
        self.active_chat_profile_changed.emit(profile_id)
        self.chat_profiles_changed.emit()

    def save_skin(self, skin_id: str) -> None:
        previous = self.settings.skin_id
        self.settings.skin_id = skin_id
        try:
            self.store.save_settings()
        except Exception:
            self.settings.skin_id = previous
            raise

    def reset_all(self) -> None:
        self._chat_profiles.delete_all_secrets()
        self.store.reset()
        if sys.platform == "darwin":
            self.set_show_dock_icon(self.settings.window.show_dock_icon)
        self.settings_reset.emit()
        self.emit_initial_state()

    def _set_setting(self, path: str, value: object, assign) -> None:
        assign(value)
        self.store.save_settings()
        self.setting_changed.emit(path, value)

    def _role(self, role_id: str | None) -> Role | None:
        return self._roles.find(role_id)

    def _chat_profile(self, profile_id: str | None) -> ChatProfile | None:
        return self._chat_profiles.find(profile_id)
