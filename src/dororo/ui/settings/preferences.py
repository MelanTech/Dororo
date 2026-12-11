"""General, interaction, display, Dynamic Island, and about settings pages."""

from __future__ import annotations

import sys
from contextlib import redirect_stdout
from io import StringIO

with redirect_stdout(StringIO()):
    from qfluentwidgets import FluentIcon as FIF
    from qfluentwidgets import PushSettingCard, SettingCardGroup

from dororo.core.constants import WindowConstants
from dororo.i18n import t
from dororo.ui.settings.widgets import SettingsPage


class PreferencesPagesMixin:
    def _build_general_page(self) -> SettingsPage:
        page = SettingsPage("general")

        startup = SettingCardGroup(t("settings.group.startup_window"), page.content)
        self._startup_group = startup
        self._startup_auto_start_card = self._switch_card(
            FIF.POWER_BUTTON,
            t("settings.startup_auto_start.title"),
            t("settings.startup_auto_start.content"),
            False,
        )
        self._auto_hide_fullscreen_card = self._switch_card(
            FIF.FULL_SCREEN,
            t("settings.auto_hide_fullscreen.title"),
            t("settings.auto_hide_fullscreen.content"),
            False,
        )
        self._remember_window_state_card = self._switch_card(
            FIF.SAVE,
            t("settings.remember_window_state.title"),
            t("settings.remember_window_state.content"),
            True,
        )
        self._show_on_all_spaces_card = None
        self._show_dock_icon_card = None
        if sys.platform == "darwin":
            self._show_dock_icon_card = self._switch_card(
                FIF.APPLICATION,
                t("settings.show_dock_icon.title"),
                t("settings.show_dock_icon.content"),
                True,
            )
            self._show_dock_icon_card.checkedChanged.connect(self._settings.set_show_dock_icon)
            self._show_on_all_spaces_card = self._switch_card(
                FIF.LAYOUT,
                t("settings.show_on_all_spaces.title"),
                t("settings.show_on_all_spaces.content"),
                True,
            )
        self._startup_auto_start_card.checkedChanged.connect(self._settings.set_startup_auto_start)
        self._auto_hide_fullscreen_card.checkedChanged.connect(
            self._settings.set_auto_hide_fullscreen
        )
        self._remember_window_state_card.checkedChanged.connect(
            self._settings.set_remember_window_state
        )
        if self._show_on_all_spaces_card is not None:
            self._show_on_all_spaces_card.checkedChanged.connect(
                self._settings.set_show_on_all_spaces
            )
        startup_cards = [
            self._startup_auto_start_card,
            self._auto_hide_fullscreen_card,
            self._remember_window_state_card,
        ]
        if self._show_on_all_spaces_card is not None:
            startup_cards.append(self._show_on_all_spaces_card)
        if self._show_dock_icon_card is not None:
            startup_cards.append(self._show_dock_icon_card)
        startup.addSettingCards(startup_cards)

        interface = SettingCardGroup(t("settings.group.interface"), page.content)
        self._interface_group = interface
        self._theme_card, self._theme_combo = self._combo_card(
            FIF.PALETTE,
            t("settings.theme.title"),
            t("settings.theme.content"),
            [t("settings.theme.system"), t("settings.theme.light"), t("settings.theme.dark")],
        )
        self._theme_combo.currentIndexChanged.connect(self._set_theme_mode)
        self._language_card, self._language_combo = self._combo_card(
            FIF.LANGUAGE,
            t("settings.language.title"),
            t("settings.language.content"),
            [t("settings.language.zh_CN"), t("settings.language.en_US")],
        )
        self._language_combo.currentIndexChanged.connect(
            lambda index: self._settings.set_language(("zh_CN", "en_US")[max(0, min(1, index))])
        )
        self._reset_position_card = PushSettingCard(
            t("settings.reset_position.action"),
            FIF.MOVE,
            t("settings.reset_position.title"),
            t("settings.reset_position.content"),
        )
        self._reset_position_card.clicked.connect(self._settings.request_reset_window_position)
        interface.addSettingCards(
            [
                self._theme_card,
                self._language_card,
                self._reset_position_card,
            ]
        )

        page.add_group(startup)
        page.add_group(interface)
        page.finish()
        return page

    def _build_interaction_page(self) -> SettingsPage:
        page = SettingsPage("interaction")

        behavior = SettingCardGroup(t("settings.group.basic_interaction"), page.content)
        self._behavior_group = behavior
        self._always_on_top_card = self._switch_card(
            FIF.PIN,
            t("settings.always_on_top.title"),
            t("settings.always_on_top.content"),
            True,
        )
        self._mouse_follow_card = self._switch_card(
            FIF.VIEW,
            t("settings.mouse_follow.title"),
            t("settings.mouse_follow.content"),
            True,
        )
        self._random_wander_card = self._switch_card(
            FIF.CAR,
            t("settings.random_wander.title"),
            t("settings.random_wander.content"),
            False,
        )
        self._wander_style_card, self._wander_style_combo = self._combo_card(
            FIF.SPEED_HIGH,
            t("settings.wander_style.title"),
            t("settings.wander_style.content"),
            [
                t("settings.wander_style.calm"),
                t("settings.wander_style.lively"),
                t("settings.wander_style.playful"),
            ],
        )
        self._always_on_top_card.checkedChanged.connect(self._settings.set_always_on_top)
        self._mouse_follow_card.checkedChanged.connect(self._settings.set_mouse_follow)
        self._random_wander_card.checkedChanged.connect(self._settings.set_random_wander)
        self._wander_style_combo.currentIndexChanged.connect(
            lambda index: self._settings.set_wander_style(
                ("calm", "lively", "playful")[max(0, min(2, index))]
            )
        )
        self._full_input_passthrough_card = self._switch_card(
            FIF.TRANSPARENT,
            t("settings.full_input_passthrough.title"),
            t("settings.full_input_passthrough.content"),
            False,
        )
        self._full_input_passthrough_card.checkedChanged.connect(
            self._settings.set_full_input_passthrough
        )
        self._file_feeding_card = self._switch_card(
            FIF.FOLDER,
            t("settings.file_feeding.title"),
            t("settings.file_feeding.content"),
            False,
        )
        self._file_feeding_card.checkedChanged.connect(self._settings.set_file_feeding)
        behavior.addSettingCards(
            [
                self._always_on_top_card,
                self._mouse_follow_card,
                self._random_wander_card,
                self._wander_style_card,
                self._full_input_passthrough_card,
                self._file_feeding_card,
            ]
        )

        docking = SettingCardGroup(t("settings.group.docking"), page.content)
        self._docking_group = docking
        self._dock_mode_card, self._dock_scope_combo = self._combo_card(
            FIF.LAYOUT,
            t("settings.dock_scope.title"),
            t("settings.dock_scope.content"),
            [t("settings.dock_scope.work_area"), t("settings.dock_scope.screen")],
        )
        self._screen_edge_dock_card = self._switch_card(
            FIF.FIT_PAGE,
            t("settings.screen_edge_dock.title"),
            t("settings.screen_edge_dock.content"),
            True,
        )
        self._window_attachment_card = self._switch_card(
            FIF.APPLICATION,
            t("settings.window_attachment.title"),
            t("settings.window_attachment.content"),
            True,
        )
        self._screen_edge_dock_card.checkedChanged.connect(self._settings.set_screen_edge_dock)
        self._window_attachment_card.checkedChanged.connect(self._settings.set_window_attachment)
        self._dock_scope_combo.currentIndexChanged.connect(
            lambda index: self._settings.set_dock_scope(
                ("work_area", "screen")[max(0, min(1, index))]
            )
        )
        docking.addSettingCards(
            [
                self._screen_edge_dock_card,
                self._window_attachment_card,
                self._dock_mode_card,
            ]
        )

        page.add_group(behavior)
        page.add_group(docking)
        page.finish()
        return page

    def _build_display_page(self) -> SettingsPage:
        page = SettingsPage("display")

        pet = SettingCardGroup(t("settings.group.pet_display"), page.content)
        self._pet_group = pet
        (
            self._scale_card,
            self._pet_scale_slider,
            self._pet_scale_label,
        ) = self._slider_card(
            FIF.ZOOM,
            t("settings.pet_scale.title"),
            t("settings.pet_scale.content"),
            WindowConstants.MIN_SCALE_PERCENT,
            WindowConstants.MAX_SCALE_PERCENT,
            100,
            "%",
        )
        self._pet_scale_slider.valueChanged.connect(self._settings.set_pet_scale)
        (
            self._opacity_card,
            self._pet_opacity_slider,
            self._pet_opacity_label,
        ) = self._slider_card(
            FIF.TRANSPARENT,
            t("settings.pet_opacity.title"),
            t("settings.pet_opacity.content"),
            0,
            100,
            100,
            "%",
        )
        self._pet_opacity_slider.valueChanged.connect(self._settings.set_pet_opacity)
        self._reset_size_card = PushSettingCard(
            t("settings.reset_size.action"),
            FIF.ZOOM_OUT,
            t("settings.reset_size.title"),
            t("settings.reset_size.content"),
        )
        self._reset_size_card.clicked.connect(lambda: self._settings.set_pet_scale(100))
        pet.addSettingCards(
            [
                self._scale_card,
                self._opacity_card,
                self._reset_size_card,
            ]
        )
        rendering = SettingCardGroup(t("settings.group.rendering"), page.content)
        self._rendering_group = rendering
        (
            self._fps_limit_card,
            self._fps_limit_slider,
            self._fps_limit_label,
        ) = self._slider_card(
            FIF.STOP_WATCH,
            t("settings.fps_limit.title"),
            t("settings.fps_limit.content"),
            30,
            200,
            60,
            " FPS",
        )
        self._fps_limit_slider.valueChanged.connect(self._settings.set_fps_limit)
        self._vsync_card = self._switch_card(
            FIF.SYNC,
            t("settings.vsync.title"),
            t("settings.vsync.content"),
            False,
        )
        self._vsync_card.checkedChanged.connect(self._settings.set_vsync)
        rendering.addSettingCards([self._fps_limit_card, self._vsync_card])

        page.add_group(pet)
        page.add_group(rendering)
        page.finish()
        return page

    def _build_island_page(self) -> SettingsPage:
        page = SettingsPage("island")

        self._island_group = SettingCardGroup(t("settings.group.island"), page.content)
        self._island_enabled_card = self._switch_card(
            FIF.POWER_BUTTON,
            t("settings.island_enabled.title"),
            t("settings.island_enabled.content"),
            True,
        )
        self._island_enabled_card.checkedChanged.connect(self._settings.set_island_enabled)
        (
            self._island_width_card,
            self._island_width_slider,
            self._island_width_label,
        ) = self._slider_card(
            FIF.LAYOUT,
            t("settings.island_width.title"),
            t("settings.island_width.content"),
            WindowConstants.MIN_ISLAND_WIDTH_PT,
            WindowConstants.MAX_ISLAND_WIDTH_PT,
            WindowConstants.DEFAULT_ISLAND_WIDTH_PT,
            " pt",
        )
        self._island_width_slider.valueChanged.connect(self._settings.set_island_width)
        (
            self._island_expanded_width_card,
            self._island_expanded_width_slider,
            self._island_expanded_width_label,
        ) = self._slider_card(
            FIF.LAYOUT,
            t("settings.island_expanded_width.title"),
            t("settings.island_expanded_width.content"),
            WindowConstants.MIN_ISLAND_EXPANDED_WIDTH_PT,
            WindowConstants.MIN_ISLAND_EXPANDED_WIDTH_PT,
            WindowConstants.MIN_ISLAND_EXPANDED_WIDTH_PT,
            " pt",
        )
        self._island_expanded_width_slider.valueChanged.connect(
            self._settings.set_island_expanded_width
        )
        self._island_group.addSettingCards(
            [
                self._island_enabled_card,
                self._island_width_card,
                self._island_expanded_width_card,
            ]
        )

        page.add_group(self._island_group)
        page.finish()
        return page

    def _build_about_page(self) -> SettingsPage:
        page = SettingsPage("about")

        application = SettingCardGroup("Dororo", page.content)
        self._about_update_card = PushSettingCard(
            t("settings.about.update.action"),
            FIF.UPDATE,
            t("settings.about.update.title"),
            t("settings.about.update.content"),
        )
        self._about_project_card = PushSettingCard(
            t("settings.about.project.action"),
            FIF.GITHUB,
            t("settings.about.project.title"),
            t("settings.about.project.content"),
        )
        self._about_project_card.clicked.connect(self._open_project_directory)
        self._about_version_card = self._value_card(
            FIF.INFO,
            t("settings.about.version.title"),
            "Python · PySide6 · live2d-py",
            "0.1.0",
        )
        application.addSettingCards(
            [
                self._about_version_card,
                self._about_update_card,
                self._about_project_card,
            ]
        )

        maintenance = SettingCardGroup(t("settings.group.maintenance"), page.content)
        self._maintenance_group = maintenance
        self._about_data_dir_card = PushSettingCard(
            t("settings.about.project.action"),
            FIF.FOLDER,
            t("settings.about.data_dir.title"),
            t("settings.about.data_dir.content"),
        )
        self._about_data_dir_card.clicked.connect(self._open_config_directory)
        self._about_log_dir_card = PushSettingCard(
            t("settings.about.project.action"),
            FIF.DOCUMENT,
            t("settings.about.log_dir.title"),
            t("settings.about.log_dir.content"),
        )
        self._about_log_dir_card.clicked.connect(self._open_log_directory)
        self._about_reset_card = PushSettingCard(
            t("settings.about.reset_all.action"),
            FIF.DELETE,
            t("settings.about.reset_all.title"),
            t("settings.about.reset_all.content"),
        )
        self._about_reset_card.button.setProperty("danger", True)
        self._about_reset_card.clicked.connect(self._settings.reset_all)
        maintenance.addSettingCards(
            [
                self._about_data_dir_card,
                self._about_log_dir_card,
                self._about_reset_card,
            ]
        )

        page.add_group(application)
        page.add_group(maintenance)
        page.finish()
        return page
