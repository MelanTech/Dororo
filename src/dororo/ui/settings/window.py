"""Standalone Fluent-style settings window."""

from __future__ import annotations

import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QShowEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

with redirect_stdout(StringIO()):
    from qfluentwidgets import (
        FluentIcon as FIF,
    )
    from qfluentwidgets import (
        NavigationInterface,
        NavigationItemPosition,
        Theme,
        isDarkTheme,
        qconfig,
        setTheme,
        setThemeColor,
    )

from dororo.chat.connection_test import ChatConnectionTestWorker as _ChatConnectionTestWorker
from dororo.core.constants import WindowConstants, island_expanded_width_range
from dororo.i18n import t
from dororo.settings.controller import SettingsController
from dororo.ui.constants import SettingsWindowConstants
from dororo.ui.settings.chat_profiles import ChatProfilesPageMixin
from dororo.ui.settings.helpers import SettingsUiHelpersMixin
from dororo.ui.settings.preferences import PreferencesPagesMixin
from dororo.ui.settings.roles import RolesPageMixin
from dororo.ui.settings.skins import SkinsPage
from dororo.ui.settings.widgets import ChatModelListItem, RoleListItem
from dororo.ui.styles import load_stylesheet, set_style_property


class SettingsWindow(
    PreferencesPagesMixin,
    ChatProfilesPageMixin,
    RolesPageMixin,
    SettingsUiHelpersMixin,
    QWidget,
):
    """Present side-tabbed Fluent setting pages backed by SettingsController."""

    visibility_changed = Signal(bool)

    _PINK_THEME_COLOR = QColor("#FA8BBC")
    _LIGHT_BACKGROUND = QColor("#FFFAFB")
    _LIGHT_NAVIGATION_BACKGROUND = QColor("#FFF1F6")
    _DARK_BACKGROUND = QColor("#202020")

    def __init__(
        self,
        settings: SettingsController,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self._settings = settings
        self._theme_mode = self._theme_from_key(settings.settings.ui.theme)
        setThemeColor(self._PINK_THEME_COLOR)
        setTheme(self._theme_mode)

        self.setObjectName("settingsWindow")
        self.setStyleSheet(load_stylesheet("settings.qss"))
        set_style_property(self, "theme", "dark" if isDarkTheme() else "light")
        self.setWindowTitle(t("settings.title"))
        self.resize(
            SettingsWindowConstants.DEFAULT_WIDTH,
            SettingsWindowConstants.DEFAULT_HEIGHT,
        )
        self.setMinimumSize(
            SettingsWindowConstants.MIN_WIDTH,
            SettingsWindowConstants.MIN_HEIGHT,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

        self._navigation = NavigationInterface(
            self,
            showMenuButton=True,
            showReturnButton=False,
            collapsible=True,
        )
        self._navigation.setExpandWidth(SettingsWindowConstants.NAVIGATION_WIDTH)
        self._stack = QStackedWidget(self)
        self._pages: dict[str, QWidget] = {}
        self._roles: list[dict[str, str | bool]] = settings.roles_for_ui()
        self._active_role_id: str | None = settings.settings.chat.active_role_id
        self._selected_role_id: str | None = None
        self._role_items: dict[str, RoleListItem] = {}
        self._syncing_role_editor = False
        self._chat_models: list[dict[str, object]] = settings.chat_profiles_for_ui()
        self._active_chat_model_id: str | None = settings.settings.chat.active_profile_id
        self._selected_chat_model_id: str | None = None
        self._chat_model_items: dict[str, ChatModelListItem] = {}
        self._syncing_chat_model_editor = False
        self._chat_connection_test_worker: _ChatConnectionTestWorker | None = None

        content_panel = QWidget(self)

        content_layout = QVBoxLayout(content_panel)
        content_layout.setContentsMargins(28, 16, 28, 20)
        content_layout.setSpacing(0)
        content_layout.addWidget(self._stack, 1)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._navigation)
        layout.addWidget(content_panel, 1)

        self._add_page(
            "general",
            t("settings.nav.general"),
            FIF.SETTING,
            self._build_general_page(),
        )
        self._add_page(
            "interaction",
            t("settings.nav.interaction"),
            FIF.GAME,
            self._build_interaction_page(),
        )
        self._add_page(
            "display",
            t("settings.nav.display"),
            FIF.BRIGHTNESS,
            self._build_display_page(),
        )
        self._island_width_card = None
        if sys.platform == "darwin":
            self._add_page(
                "island",
                t("settings.nav.island"),
                FIF.LAYOUT,
                self._build_island_page(),
            )
        self._skins = SkinsPage(
            getattr(parent, "current_skin", lambda: None), getattr(parent, "apply_skin", None)
        )
        self._add_page("skins", t("settings.nav.skins"), FIF.BRIGHTNESS, self._skins)
        self._add_page("ai", t("settings.nav.ai"), FIF.ROBOT, self._build_ai_page())
        self._add_page("persona", t("settings.nav.persona"), FIF.EDIT, self._build_persona_page())
        self._add_page(
            "about",
            t("settings.nav.about"),
            FIF.INFO,
            self._build_about_page(),
            NavigationItemPosition.BOTTOM,
        )

        self._navigation.expand(False)
        self._navigation.setFixedWidth(SettingsWindowConstants.NAVIGATION_WIDTH)
        self._navigation.setCurrentItem("general")
        self._stack.setCurrentWidget(self._pages["general"])
        qconfig.themeChanged.connect(self._on_qfluent_theme_changed)
        self._connect_settings_controller()
        self._sync_controls_from_settings()

    def show_and_activate(self) -> None:
        """Show the single settings window and bring it to the foreground."""
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    @staticmethod
    def _theme_from_key(theme: str) -> Theme:
        if theme == "light":
            return Theme.LIGHT
        if theme == "dark":
            return Theme.DARK
        return Theme.AUTO

    @staticmethod
    def _theme_key(index: int) -> str:
        return ("system", "light", "dark")[max(0, min(2, index))]

    @staticmethod
    def _theme_index(theme: str) -> int:
        return {"system": 0, "light": 1, "dark": 2}.get(theme, 0)

    def set_random_wander_enabled(self, enabled: bool) -> None:
        """Synchronize the runtime random-wander state without emitting a change."""
        self._set_switch_checked(self._random_wander_card, enabled)

    def set_wander_style(self, style: str) -> None:
        """Synchronize the autonomous activity style without emitting a change."""
        self._set_combo_index(
            self._wander_style_combo,
            {"calm": 0, "lively": 1, "playful": 2}.get(style, 1),
        )

    def set_full_input_passthrough_enabled(self, enabled: bool) -> None:
        """Synchronize the runtime whole-window pass-through state without feedback."""
        self._set_switch_checked(self._full_input_passthrough_card, enabled)

    def set_pet_opacity(self, percent: int) -> None:
        """Synchronize the desktop-pet opacity slider without emitting a change."""
        percent = max(0, min(100, percent))
        if self._pet_opacity_slider.value() == percent:
            return
        self._pet_opacity_slider.blockSignals(True)
        self._pet_opacity_slider.setValue(percent)
        self._pet_opacity_slider.blockSignals(False)
        self._pet_opacity_label.setText(f"{percent}%")

    def set_pet_scale(self, percent: int) -> None:
        """Synchronize the desktop-pet size slider without emitting a change."""
        percent = max(
            WindowConstants.MIN_SCALE_PERCENT,
            min(WindowConstants.MAX_SCALE_PERCENT, percent),
        )
        self._set_slider_value(
            self._pet_scale_slider,
            self._pet_scale_label,
            percent,
            "%",
        )

    def _set_island_width(self, width_pt: int) -> None:
        if self._island_width_card is not None:
            self._set_slider_value(
                self._island_width_slider, self._island_width_label, width_pt, " pt"
            )
            self._refresh_island_expanded_width()

    def _set_island_enabled(self, enabled: bool) -> None:
        if self._island_width_card is not None:
            self._set_switch_checked(self._island_enabled_card, enabled)

    def _refresh_island_expanded_width(self) -> None:
        self._set_island_expanded_width(self._settings.settings.window.island_expanded_width_pt)

    def _set_island_expanded_width(self, width_pt: int | None) -> None:
        if self._island_width_card is None:
            return
        slider = self._island_expanded_width_slider
        screen_width = self._settings.island_screen_width
        if screen_width <= 0:
            slider.setEnabled(False)
            return

        collapsed_width = self._settings.settings.window.island_width_pt
        minimum, maximum = island_expanded_width_range(screen_width, collapsed_width)
        suffix = " pt"
        if width_pt is None:
            width_pt = collapsed_width + WindowConstants.ISLAND_AUTO_WIDTH_GROWTH_PT
            suffix = t("settings.island_expanded_width.auto_suffix")
        width_pt = min(maximum, max(minimum, width_pt))
        blocked = slider.blockSignals(True)
        slider.setRange(minimum, maximum)
        self._set_slider_value(slider, self._island_expanded_width_label, width_pt, suffix)
        slider.blockSignals(blocked)
        slider.setEnabled(minimum < maximum)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._apply_native_window_appearance()
        self.visibility_changed.emit(True)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.visibility_changed.emit(False)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        background = self._DARK_BACKGROUND if isDarkTheme() else self._LIGHT_BACKGROUND
        navigation_background = (
            self._DARK_BACKGROUND if isDarkTheme() else self._LIGHT_NAVIGATION_BACKGROUND
        )
        painter.fillRect(self.rect(), background)
        painter.fillRect(
            0,
            0,
            self._navigation.width(),
            self.height(),
            navigation_background,
        )

    def _set_theme_mode(self, index: int) -> None:
        self._settings.set_theme(self._theme_key(index))

    def _apply_theme(self, theme: str) -> None:
        self._theme_mode = self._theme_from_key(theme)
        setThemeColor(self._PINK_THEME_COLOR)
        setTheme(self._theme_mode)
        set_style_property(self, "theme", "dark" if isDarkTheme() else "light")
        self._apply_native_window_appearance()
        self.update()

    def _on_qfluent_theme_changed(self, _theme: Theme) -> None:
        """Refresh custom window surfaces after a system theme transition."""
        del _theme
        set_style_property(self, "theme", "dark" if isDarkTheme() else "light")
        self.update()

    def _apply_native_window_appearance(self) -> None:
        """Match macOS title-bar appearance to the selected Fluent theme."""
        if self._theme_mode is Theme.AUTO:
            appearance_name = None
        elif self._theme_mode is Theme.DARK:
            appearance_name = "NSAppearanceNameDarkAqua"
        else:
            appearance_name = "NSAppearanceNameAqua"

        try:
            import objc
            from AppKit import NSAppearance

            view = objc.objc_object(c_void_p=int(self.winId()))
            native_window = view.window()
            appearance = (
                NSAppearance.appearanceNamed_(appearance_name)
                if appearance_name is not None
                else None
            )
            native_window.setAppearance_(appearance)
        except Exception:
            return

    def _connect_settings_controller(self) -> None:
        self._settings.settings_reset.connect(self._sync_controls_from_settings)
        self._settings.setting_changed.connect(self._on_setting_changed)
        self._settings.show_dock_icon_changed.connect(self._sync_dock_icon)
        self._settings.always_on_top_changed.connect(
            lambda enabled: self._set_switch_checked(self._always_on_top_card, enabled)
        )
        self._settings.show_on_all_spaces_changed.connect(
            lambda enabled: (
                self._set_switch_checked(self._show_on_all_spaces_card, enabled)
                if self._show_on_all_spaces_card is not None
                else None
            )
        )
        self._settings.mouse_follow_changed.connect(
            lambda enabled: self._set_switch_checked(self._mouse_follow_card, enabled)
        )
        self._settings.random_wander_changed.connect(self.set_random_wander_enabled)
        self._settings.file_feeding_changed.connect(
            lambda enabled: self._set_switch_checked(self._file_feeding_card, enabled)
        )
        self._settings.wander_style_changed.connect(self.set_wander_style)
        self._settings.screen_edge_dock_changed.connect(
            lambda enabled: self._set_switch_checked(
                self._screen_edge_dock_card,
                enabled,
            )
        )
        self._settings.window_attachment_changed.connect(
            lambda enabled: self._set_switch_checked(
                self._window_attachment_card,
                enabled,
            )
        )
        self._settings.full_input_passthrough_changed.connect(
            self.set_full_input_passthrough_enabled
        )
        self._settings.pet_opacity_changed.connect(self.set_pet_opacity)
        self._settings.pet_scale_changed.connect(self.set_pet_scale)
        self._settings.island_width_changed.connect(self._set_island_width)
        self._settings.island_enabled_changed.connect(self._set_island_enabled)
        self._settings.island_expanded_width_changed.connect(self._set_island_expanded_width)
        self._settings.island_screen_width_changed.connect(self._refresh_island_expanded_width)
        self._settings.fps_limit_changed.connect(
            lambda value: self._set_slider_value(
                self._fps_limit_slider,
                self._fps_limit_label,
                value,
                " FPS",
            )
        )
        self._settings.vsync_changed.connect(self._set_vsync_enabled)
        self._settings.theme_changed.connect(self._apply_theme)
        self._settings.language_changed.connect(
            lambda language: self._set_combo_index(
                self._language_combo,
                0 if language == "zh_CN" else 1,
            )
        )
        self._settings.language_changed.connect(self.retranslate_ui)
        self._settings.dock_scope_changed.connect(
            lambda scope: self._set_combo_index(
                self._dock_scope_combo,
                1 if scope == "screen" else 0,
            )
        )
        self._settings.roles_changed.connect(self._on_roles_changed)
        self._settings.active_role_changed.connect(self._on_active_role_changed)
        self._settings.chat_profiles_changed.connect(self._on_chat_profiles_changed)
        self._settings.active_chat_profile_changed.connect(self._on_active_chat_model_changed)

    def _sync_controls_from_settings(self) -> None:
        settings = self._settings.settings
        self._sync_dock_icon(settings.window.show_dock_icon)
        self._set_switch_checked(
            self._startup_auto_start_card,
            settings.startup_auto_start,
        )
        self._set_switch_checked(
            self._auto_hide_fullscreen_card,
            settings.window.auto_hide_fullscreen,
        )
        self._set_switch_checked(
            self._remember_window_state_card,
            settings.window.remember_window_state,
        )
        self._set_combo_index(self._theme_combo, self._theme_index(settings.ui.theme))
        self._set_combo_index(
            self._language_combo,
            0 if settings.ui.language == "zh_CN" else 1,
        )
        self._set_switch_checked(
            self._always_on_top_card,
            settings.window.always_on_top,
        )
        if self._show_on_all_spaces_card is not None:
            self._set_switch_checked(
                self._show_on_all_spaces_card,
                settings.window.show_on_all_spaces,
            )
        self._set_switch_checked(
            self._mouse_follow_card,
            settings.interaction.mouse_follow,
        )
        self._set_switch_checked(
            self._random_wander_card,
            settings.interaction.random_wander,
        )
        self._set_switch_checked(
            self._file_feeding_card,
            settings.interaction.file_feeding_enabled,
        )
        self.set_wander_style(settings.interaction.wander_style)
        self._set_switch_checked(
            self._full_input_passthrough_card,
            settings.window.full_input_passthrough,
        )
        self._set_switch_checked(
            self._screen_edge_dock_card,
            settings.interaction.screen_edge_dock,
        )
        self._set_switch_checked(
            self._window_attachment_card,
            settings.interaction.window_attachment,
        )
        self._set_combo_index(
            self._dock_scope_combo,
            1 if settings.interaction.dock_scope == "screen" else 0,
        )
        self.set_pet_scale(settings.window.scale_percent)
        self._set_island_width(settings.window.island_width_pt)
        self._set_island_enabled(settings.window.island_enabled)
        self.set_pet_opacity(settings.window.opacity_percent)
        self._set_slider_value(
            self._fps_limit_slider,
            self._fps_limit_label,
            settings.display.fps_limit,
            " FPS",
        )
        self._set_vsync_enabled(settings.display.vsync)
        self._apply_theme(settings.ui.theme)

        self._roles = self._settings.roles_for_ui()
        self._active_role_id = settings.chat.active_role_id
        self._render_role_library()
        self._select_role(
            self._active_role_id or (str(self._roles[0]["id"]) if self._roles else None)
        )

        self._chat_models = self._settings.chat_profiles_for_ui()
        self._active_chat_model_id = settings.chat.active_profile_id
        self._render_chat_model_library()
        self._select_chat_model(
            self._active_chat_model_id
            or (str(self._chat_models[0]["id"]) if self._chat_models else None)
        )

    def retranslate_ui(self, _language: str | None = None) -> None:
        """Refresh stable settings-window text after the selected language changes."""
        del _language
        self.setWindowTitle(t("settings.title"))
        self._set_navigation_texts()
        if self._stack.currentWidget() is self._skins:
            self._skins.refresh()
        self._set_group_title(self._startup_group, "settings.group.startup_window")
        self._set_group_title(self._interface_group, "settings.group.interface")
        self._set_group_title(self._behavior_group, "settings.group.basic_interaction")
        self._set_group_title(self._docking_group, "settings.group.docking")
        self._set_group_title(self._pet_group, "settings.group.pet_display")
        self._set_group_title(self._rendering_group, "settings.group.rendering")
        self._set_group_title(self._maintenance_group, "settings.group.maintenance")
        self._set_card_text(
            self._startup_auto_start_card,
            "settings.startup_auto_start.title",
            "settings.startup_auto_start.content",
        )
        self._set_card_text(
            self._auto_hide_fullscreen_card,
            "settings.auto_hide_fullscreen.title",
            "settings.auto_hide_fullscreen.content",
        )
        self._set_card_text(
            self._remember_window_state_card,
            "settings.remember_window_state.title",
            "settings.remember_window_state.content",
        )
        if self._show_on_all_spaces_card is not None:
            self._set_card_text(
                self._show_on_all_spaces_card,
                "settings.show_on_all_spaces.title",
                "settings.show_on_all_spaces.content",
            )
        if self._show_dock_icon_card is not None:
            self._set_card_text(
                self._show_dock_icon_card,
                "settings.show_dock_icon.title",
                "settings.show_dock_icon.content",
            )
        self._set_card_text(self._theme_card, "settings.theme.title", "settings.theme.content")
        self._set_combo_items(
            self._theme_combo,
            [t("settings.theme.system"), t("settings.theme.light"), t("settings.theme.dark")],
        )
        self._set_card_text(
            self._language_card,
            "settings.language.title",
            "settings.language.content",
        )
        self._set_combo_items(
            self._language_combo,
            [t("settings.language.zh_CN"), t("settings.language.en_US")],
        )
        self._set_card_text(
            self._reset_position_card,
            "settings.reset_position.title",
            "settings.reset_position.content",
        )
        self._reset_position_card.button.setText(t("settings.reset_position.action"))
        self._set_card_text(
            self._always_on_top_card,
            "settings.always_on_top.title",
            "settings.always_on_top.content",
        )
        self._set_card_text(
            self._mouse_follow_card,
            "settings.mouse_follow.title",
            "settings.mouse_follow.content",
        )
        self._set_card_text(
            self._random_wander_card,
            "settings.random_wander.title",
            "settings.random_wander.content",
        )
        self._set_card_text(
            self._wander_style_card,
            "settings.wander_style.title",
            "settings.wander_style.content",
        )
        self._set_combo_items(
            self._wander_style_combo,
            [
                t("settings.wander_style.calm"),
                t("settings.wander_style.lively"),
                t("settings.wander_style.playful"),
            ],
        )
        self._set_card_text(
            self._full_input_passthrough_card,
            "settings.full_input_passthrough.title",
            "settings.full_input_passthrough.content",
        )
        self._set_card_text(
            self._file_feeding_card,
            "settings.file_feeding.title",
            "settings.file_feeding.content",
        )
        self._set_card_text(
            self._dock_mode_card,
            "settings.dock_scope.title",
            "settings.dock_scope.content",
        )
        self._set_combo_items(
            self._dock_scope_combo,
            [t("settings.dock_scope.work_area"), t("settings.dock_scope.screen")],
        )
        self._set_card_text(
            self._screen_edge_dock_card,
            "settings.screen_edge_dock.title",
            "settings.screen_edge_dock.content",
        )
        self._set_card_text(
            self._window_attachment_card,
            "settings.window_attachment.title",
            "settings.window_attachment.content",
        )
        self._set_card_text(
            self._scale_card,
            "settings.pet_scale.title",
            "settings.pet_scale.content",
        )
        if self._island_width_card is not None:
            self._set_group_title(self._island_group, "settings.group.island")
            self._set_card_text(
                self._island_enabled_card,
                "settings.island_enabled.title",
                "settings.island_enabled.content",
            )
            self._set_card_text(
                self._island_width_card,
                "settings.island_width.title",
                "settings.island_width.content",
            )
            self._set_card_text(
                self._island_expanded_width_card,
                "settings.island_expanded_width.title",
                "settings.island_expanded_width.content",
            )
            self._set_island_enabled(self._settings.settings.window.island_enabled)
            self._refresh_island_expanded_width()
        self._set_card_text(
            self._opacity_card,
            "settings.pet_opacity.title",
            "settings.pet_opacity.content",
        )
        self._set_card_text(
            self._reset_size_card,
            "settings.reset_size.title",
            "settings.reset_size.content",
        )
        self._reset_size_card.button.setText(t("settings.reset_size.action"))
        self._set_card_text(
            self._fps_limit_card,
            "settings.fps_limit.title",
            "settings.fps_limit.content",
        )
        self._set_card_text(self._vsync_card, "settings.vsync.title", "settings.vsync.content")
        self._chat_model_library_title.setText(t("settings.chat_model.library"))
        self._new_chat_model_button.setText(t("settings.chat_model.new"))
        self._import_chat_model_button.setText(t("settings.chat_model.import"))
        self._export_chat_model_button.setText(t("settings.chat_model.export"))
        self._chat_model_empty_title.setText(t("settings.chat_model.empty.title"))
        self._chat_model_empty_description.setText(t("settings.chat_model.empty.content"))
        self._create_first_chat_model_button.setText(t("settings.chat_model.new"))
        self._chat_model_active_badge.setText(t("settings.chat_model.active"))
        self._activate_chat_model_button.setText(t("settings.chat_model.activate"))
        self._chat_model_name_label.setText(t("settings.chat_model.name"))
        self._chat_model_name_input.setPlaceholderText(t("settings.chat_model.name.placeholder"))
        self._chat_model_provider_label.setText(t("settings.chat_model.provider"))
        self._chat_model_identifier_label.setText(t("settings.chat_model.model"))
        self._chat_model_identifier_input.setPlaceholderText(
            t("settings.chat_model.model.placeholder")
        )
        self._chat_model_secure_storage_label.setText(t("settings.chat_model.secure_storage"))
        self._chat_model_api_key_input.setPlaceholderText(
            t("settings.chat_model.api_key.placeholder")
        )
        self._chat_model_test_button.setText(t("settings.chat_model.test"))
        self._chat_model_stream_label.setText(t("settings.chat_model.stream"))
        self._chat_model_stream_description.setText(t("settings.chat_model.stream.content"))
        self._chat_model_stream_switch.setOnText(t("settings.switch.on"))
        self._chat_model_stream_switch.setOffText(t("settings.switch.off"))
        self._chat_model_reasoning_effort_label.setText(t("settings.chat_model.reasoning_effort"))
        self._chat_model_reasoning_effort_description.setText(
            t("settings.chat_model.reasoning_effort.content")
        )
        self._chat_model_temperature_label.setText(t("settings.chat_model.temperature"))
        self._chat_model_max_tokens_label.setText(t("settings.chat_model.max_tokens"))
        self._chat_model_context_count_label.setText(t("settings.chat_model.context_count"))
        self._chat_model_auto_save_label.setText(t("settings.chat_model.auto_save"))
        self._copy_chat_model_button.setText(t("settings.chat_model.copy"))
        self._delete_chat_model_button.setText(t("settings.chat_model.delete"))
        self._role_library_title.setText(t("settings.role.library"))
        self._new_role_button.setText(t("settings.role.new"))
        self._import_role_button.setText(t("settings.role.import"))
        self._export_role_button.setText(t("settings.role.export"))
        self._role_empty_title.setText(t("settings.role.empty.title"))
        self._role_empty_description.setText(t("settings.role.empty.content"))
        self._create_first_role_button.setText(t("settings.role.new"))
        self._role_active_badge.setText(t("settings.role.active"))
        self._role_name_label.setText(t("settings.role.name"))
        self._role_name_input.setPlaceholderText(t("settings.role.name.placeholder"))
        self._role_summary_label.setText(t("settings.role.summary"))
        self._role_summary_input.setPlaceholderText(t("settings.role.summary.placeholder"))
        self._role_prompt_hint.setText(t("settings.role.prompt_hint"))
        self._role_prompt_editor.setPlaceholderText(t("settings.role.prompt.placeholder"))
        self._role_auto_save_label.setText(t("settings.role.auto_save"))
        self._copy_role_button.setText(t("settings.role.copy"))
        self._delete_role_button.setText(t("settings.role.delete"))
        self._set_card_text(
            self._about_version_card,
            "settings.about.version.title",
            None,
        )
        self._set_card_text(
            self._about_update_card,
            "settings.about.update.title",
            "settings.about.update.content",
        )
        self._about_update_card.button.setText(t("settings.about.update.action"))
        self._set_card_text(
            self._about_project_card,
            "settings.about.project.title",
            "settings.about.project.content",
        )
        self._about_project_card.button.setText(t("settings.about.project.action"))
        self._set_card_text(
            self._about_data_dir_card,
            "settings.about.data_dir.title",
            "settings.about.data_dir.content",
        )
        self._about_data_dir_card.button.setText(t("settings.about.project.action"))
        self._set_card_text(
            self._about_log_dir_card,
            "settings.about.log_dir.title",
            "settings.about.log_dir.content",
        )
        self._about_log_dir_card.button.setText(t("settings.about.project.action"))
        self._set_card_text(
            self._about_reset_card,
            "settings.about.reset_all.title",
            "settings.about.reset_all.content",
        )
        self._about_reset_card.button.setText(t("settings.about.reset_all.action"))
        self._sync_controls_from_settings()

    def _sync_dock_icon(self, enabled: bool) -> None:
        if self._show_dock_icon_card is not None:
            self._set_switch_checked(self._show_dock_icon_card, enabled)

    def _on_setting_changed(self, path: str, value: object) -> None:
        if path == "startup_auto_start":
            self._set_switch_checked(self._startup_auto_start_card, bool(value))
        elif path == "window.auto_hide_fullscreen":
            self._set_switch_checked(self._auto_hide_fullscreen_card, bool(value))
        elif path == "window.remember_window_state":
            self._set_switch_checked(self._remember_window_state_card, bool(value))

    def _set_vsync_enabled(self, enabled: bool) -> None:
        self._set_switch_checked(self._vsync_card, enabled)
        self._fps_limit_card.setEnabled(not enabled)
        self._fps_limit_slider.setEnabled(not enabled)
        self._fps_limit_label.setEnabled(not enabled)

    def _open_config_directory(self) -> None:
        self._settings.store.config_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._settings.store.config_dir)))

    def _open_log_directory(self) -> None:
        self._settings.store.log_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._settings.store.log_dir)))

    def _open_project_directory(self) -> None:
        if getattr(sys, "frozen", False):
            project_dir = Path(sys.executable).resolve().parent.parent.parent
        else:
            project_dir = Path(__file__).resolve().parents[4]
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(project_dir)))

    def _add_page(
        self,
        route_key: str,
        title: str,
        icon,
        page: QWidget,
        position=NavigationItemPosition.TOP,
    ) -> None:
        self._pages[route_key] = page
        self._stack.addWidget(page)

        def switch_page(checked: bool = False, item: QWidget = page) -> None:
            del checked
            self._stack.setCurrentWidget(item)

        self._navigation.addItem(
            route_key,
            icon,
            title,
            switch_page,
            position=position,
        )

    def _set_navigation_texts(self) -> None:
        for route_key, title_key in {
            "general": "settings.nav.general",
            "interaction": "settings.nav.interaction",
            "display": "settings.nav.display",
            "skins": "settings.nav.skins",
            "island": "settings.nav.island",
            "ai": "settings.nav.ai",
            "persona": "settings.nav.persona",
            "about": "settings.nav.about",
        }.items():
            item = self._navigation.widget(route_key)
            if item is not None:
                item.setText(t(title_key))
