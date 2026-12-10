"""Chat-profile library and editor page."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from urllib.parse import urlparse

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

with redirect_stdout(StringIO()):
    from qfluentwidgets import (
        BodyLabel,
        CaptionLabel,
        ComboBox,
        DoubleSpinBox,
        LineEdit,
        PasswordLineEdit,
        PrimaryPushButton,
        PushButton,
        ScrollArea,
        SimpleCardWidget,
        SpinBox,
        StrongBodyLabel,
        SwitchButton,
    )
    from qfluentwidgets import (
        FluentIcon as FIF,
    )

from dororo.chat.client import ChatProviderClient
from dororo.chat.connection_test import ChatConnectionTestWorker
from dororo.chat.models import ChatMessage, ChatRequest
from dororo.i18n import t
from dororo.ui.settings.widgets import ChatModelListItem, SettingsPage
from dororo.ui.styles import set_style_property

_ChatConnectionTestWorker = ChatConnectionTestWorker


class ChatProfilesPageMixin:
    def _build_ai_page(self) -> SettingsPage:
        page = SettingsPage("ai")
        page.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page.layout.setContentsMargins(0, 0, 0, 0)
        page.layout.setSpacing(0)

        workbench = QWidget(page.content)
        workbench.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        layout = QHBoxLayout(workbench)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(22)

        library = SimpleCardWidget(workbench)
        library.setFixedWidth(258)
        library.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Expanding,
        )
        library_layout = QVBoxLayout(library)
        library_layout.setContentsMargins(16, 16, 16, 16)
        library_layout.setSpacing(12)

        library_header = QHBoxLayout()
        self._chat_model_library_title = StrongBodyLabel(
            t("settings.chat_model.library"),
            library,
        )
        library_header.addWidget(self._chat_model_library_title)
        library_header.addStretch(1)
        self._chat_model_count_label = CaptionLabel(library)
        self._chat_model_count_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        library_header.addWidget(self._chat_model_count_label)
        library_layout.addLayout(library_header)

        self._new_chat_model_button = PrimaryPushButton(library)
        self._new_chat_model_button.setText(t("settings.chat_model.new"))
        self._new_chat_model_button.setIcon(FIF.ADD)
        self._new_chat_model_button.clicked.connect(self._add_chat_model)
        library_layout.addWidget(self._new_chat_model_button)

        self._chat_model_list_scroll = ScrollArea(library)
        self._chat_model_list_scroll.setMinimumWidth(0)
        self._chat_model_list_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self._chat_model_list_scroll.setWidgetResizable(True)
        self._chat_model_list_scroll.setFrameShape(ScrollArea.Shape.NoFrame)
        self._chat_model_list_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._chat_model_list_content = QWidget(self._chat_model_list_scroll)
        self._chat_model_list_content.setObjectName("chatModelListContent")
        self._chat_model_list_content.setMinimumWidth(0)
        self._chat_model_list_content.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self._chat_model_list_scroll.setWidget(self._chat_model_list_content)
        self._chat_model_list_layout = QVBoxLayout(self._chat_model_list_content)
        self._chat_model_list_layout.setContentsMargins(0, 0, 0, 0)
        self._chat_model_list_layout.setSpacing(4)
        library_layout.addWidget(self._chat_model_list_scroll, 1)

        library_footer = QHBoxLayout()
        library_footer.setContentsMargins(0, 0, 0, 0)
        self._import_chat_model_button = PushButton(library)
        self._import_chat_model_button.setText(t("settings.chat_model.import"))
        self._import_chat_model_button.setIcon(FIF.DOWNLOAD)
        self._export_chat_model_button = PushButton(library)
        self._export_chat_model_button.setText(t("settings.chat_model.export"))
        self._export_chat_model_button.setIcon(FIF.SHARE)
        library_footer.addWidget(self._import_chat_model_button)
        library_footer.addWidget(self._export_chat_model_button)
        library_layout.addLayout(library_footer)

        self._chat_model_editor_stack = QStackedWidget(workbench)

        empty_editor = QWidget(self._chat_model_editor_stack)
        empty_layout = QVBoxLayout(empty_editor)
        empty_layout.setContentsMargins(0, 0, 0, 0)
        empty_layout.setSpacing(10)
        empty_layout.addStretch(1)
        self._chat_model_empty_title = StrongBodyLabel(
            t("settings.chat_model.empty.title"),
            empty_editor,
        )
        self._chat_model_empty_title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._chat_model_empty_description = CaptionLabel(
            t("settings.chat_model.empty.content"),
            empty_editor,
        )
        self._chat_model_empty_description.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._create_first_chat_model_button = PrimaryPushButton(empty_editor)
        self._create_first_chat_model_button.setText(t("settings.chat_model.new"))
        self._create_first_chat_model_button.setIcon(FIF.ADD)
        self._create_first_chat_model_button.clicked.connect(self._add_chat_model)
        empty_layout.addWidget(self._chat_model_empty_title)
        empty_layout.addWidget(self._chat_model_empty_description)
        empty_layout.addSpacing(8)
        empty_layout.addWidget(
            self._create_first_chat_model_button,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        empty_layout.addStretch(1)

        editor = QWidget(self._chat_model_editor_stack)
        editor_layout = QVBoxLayout(editor)
        editor_layout.setContentsMargins(0, 2, 0, 0)
        editor_layout.setSpacing(10)

        editor_header = QHBoxLayout()
        title_layout = QVBoxLayout()
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(2)
        self._chat_model_editor_title = StrongBodyLabel(editor)
        self._chat_model_editor_summary = CaptionLabel(editor)
        self._chat_model_editor_summary.setWordWrap(True)
        title_layout.addWidget(self._chat_model_editor_title)
        title_layout.addWidget(self._chat_model_editor_summary)
        editor_header.addLayout(title_layout, 1)

        self._chat_model_active_badge = CaptionLabel(
            t("settings.chat_model.active"),
            editor,
        )
        self._chat_model_active_badge.setObjectName("settingsActiveBadge")
        self._activate_chat_model_button = PrimaryPushButton(editor)
        self._activate_chat_model_button.setText(t("settings.chat_model.activate"))
        self._activate_chat_model_button.setIcon(FIF.PLAY)
        self._activate_chat_model_button.setMinimumWidth(132)
        self._activate_chat_model_button.clicked.connect(self._activate_selected_chat_model)
        editor_header.addWidget(
            self._chat_model_active_badge,
            0,
            Qt.AlignmentFlag.AlignVCenter,
        )
        editor_header.addSpacing(6)
        editor_header.addWidget(
            self._activate_chat_model_button,
            0,
            Qt.AlignmentFlag.AlignVCenter,
        )
        editor_layout.addLayout(editor_header)

        self._chat_model_form_scroll = ScrollArea(editor)
        self._chat_model_form_scroll.setWidgetResizable(True)
        self._chat_model_form_scroll.setFrameShape(ScrollArea.Shape.NoFrame)
        self._chat_model_form_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        form_content = QWidget(self._chat_model_form_scroll)
        form_content.setObjectName("chatModelFormContent")
        self._chat_model_form_scroll.setWidget(form_content)
        form_layout = QVBoxLayout(form_content)
        form_layout.setContentsMargins(0, 8, 12, 8)
        form_layout.setSpacing(10)

        self._chat_model_name_label = BodyLabel(t("settings.chat_model.name"), form_content)
        form_layout.addWidget(self._chat_model_name_label)
        self._chat_model_name_input = LineEdit(form_content)
        self._chat_model_name_input.setPlaceholderText(t("settings.chat_model.name.placeholder"))
        self._chat_model_name_input.textChanged.connect(self._save_selected_chat_model)
        form_layout.addWidget(self._chat_model_name_input)

        self._chat_model_provider_label = BodyLabel(
            t("settings.chat_model.provider"),
            form_content,
        )
        form_layout.addWidget(self._chat_model_provider_label)
        self._chat_model_provider_combo = ComboBox(form_content)
        self._chat_model_provider_combo.addItems(
            ["OpenAI Compatible", "OpenAI Response", "Anthropic Message"]
        )
        self._chat_model_provider_combo.currentIndexChanged.connect(self._save_selected_chat_model)
        self._chat_model_provider_combo.currentIndexChanged.connect(
            self._update_chat_model_final_url_hint
        )
        form_layout.addWidget(self._chat_model_provider_combo)

        self._chat_model_base_url_label = BodyLabel("Base URL", form_content)
        form_layout.addWidget(self._chat_model_base_url_label)
        self._chat_model_base_url_input = LineEdit(form_content)
        self._chat_model_base_url_input.setPlaceholderText("https://api.example.com/v1")
        self._chat_model_base_url_input.setClearButtonEnabled(True)
        self._chat_model_base_url_input.textChanged.connect(self._save_selected_chat_model)
        self._chat_model_base_url_input.textChanged.connect(self._update_chat_model_final_url_hint)
        form_layout.addWidget(self._chat_model_base_url_input)
        self._chat_model_final_url_hint = QLabel(form_content)
        self._chat_model_final_url_hint.setObjectName("chatModelFinalUrlHint")
        self._chat_model_final_url_hint.setWordWrap(True)
        self._chat_model_final_url_hint.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._chat_model_final_url_hint.setVisible(False)
        form_layout.addWidget(self._chat_model_final_url_hint)

        self._chat_model_identifier_label = BodyLabel(
            t("settings.chat_model.model"),
            form_content,
        )
        form_layout.addWidget(self._chat_model_identifier_label)
        self._chat_model_identifier_input = LineEdit(form_content)
        self._chat_model_identifier_input.setPlaceholderText(
            t("settings.chat_model.model.placeholder")
        )
        self._chat_model_identifier_input.setClearButtonEnabled(True)
        self._chat_model_identifier_input.textChanged.connect(self._save_selected_chat_model)
        form_layout.addWidget(self._chat_model_identifier_input)

        key_header = QHBoxLayout()
        self._chat_model_api_key_label = BodyLabel("API Key", form_content)
        key_header.addWidget(self._chat_model_api_key_label)
        key_header.addStretch(1)
        self._chat_model_secure_storage_label = CaptionLabel(
            t("settings.chat_model.secure_storage"),
            form_content,
        )
        key_header.addWidget(self._chat_model_secure_storage_label)
        form_layout.addLayout(key_header)
        self._chat_model_api_key_input = PasswordLineEdit(form_content)
        self._chat_model_api_key_input.setPlaceholderText(
            t("settings.chat_model.api_key.placeholder")
        )
        self._chat_model_api_key_input.editingFinished.connect(self._save_selected_chat_model)
        form_layout.addWidget(self._chat_model_api_key_input)

        connection_actions = QHBoxLayout()
        self._chat_model_connection_status = CaptionLabel(form_content)
        self._chat_model_connection_status.setObjectName("chatModelConnectionStatus")
        self._chat_model_connection_status.setProperty("status", "neutral")
        self._chat_model_connection_status.setWordWrap(True)
        self._chat_model_connection_status.setVisible(False)
        connection_actions.addWidget(self._chat_model_connection_status, 1)
        connection_actions.addStretch(1)
        self._chat_model_test_button = PushButton(form_content)
        self._chat_model_test_button.setText(t("settings.chat_model.test"))
        self._chat_model_test_button.setIcon(FIF.CONNECT)
        self._chat_model_test_button.setFixedWidth(118)
        self._chat_model_test_button.clicked.connect(self._test_selected_chat_model_connection)
        connection_actions.addWidget(self._chat_model_test_button)
        form_layout.addLayout(connection_actions)

        response_panel = SimpleCardWidget(form_content)
        response_layout = QVBoxLayout(response_panel)
        response_layout.setContentsMargins(16, 12, 16, 12)
        response_layout.setSpacing(10)

        stream_row = QHBoxLayout()
        stream_text = QVBoxLayout()
        stream_text.setSpacing(1)
        self._chat_model_stream_label = BodyLabel(
            t("settings.chat_model.stream"),
            response_panel,
        )
        self._chat_model_stream_description = CaptionLabel(
            t("settings.chat_model.stream.content"),
            response_panel,
        )
        stream_text.addWidget(self._chat_model_stream_label)
        stream_text.addWidget(self._chat_model_stream_description)
        self._chat_model_stream_switch = SwitchButton(response_panel)
        self._chat_model_stream_switch.setOnText(t("settings.switch.on"))
        self._chat_model_stream_switch.setOffText(t("settings.switch.off"))
        self._chat_model_stream_switch.setFixedWidth(74)
        self._chat_model_stream_switch.setChecked(True)
        self._chat_model_stream_switch.checkedChanged.connect(self._save_selected_chat_model)
        stream_row.addLayout(stream_text, 1)
        stream_row.addWidget(
            self._chat_model_stream_switch,
            0,
            Qt.AlignmentFlag.AlignVCenter,
        )

        reasoning_row = QHBoxLayout()
        reasoning_text = QVBoxLayout()
        reasoning_text.setSpacing(1)
        self._chat_model_reasoning_effort_label = BodyLabel(
            t("settings.chat_model.reasoning_effort"),
            response_panel,
        )
        self._chat_model_reasoning_effort_description = CaptionLabel(
            t("settings.chat_model.reasoning_effort.content"),
            response_panel,
        )
        reasoning_text.addWidget(self._chat_model_reasoning_effort_label)
        reasoning_text.addWidget(self._chat_model_reasoning_effort_description)
        self._chat_model_reasoning_effort_combo = ComboBox(response_panel)
        self._chat_model_reasoning_effort_combo.addItems(["none", "low", "medium", "high", "xhigh"])
        self._chat_model_reasoning_effort_combo.currentIndexChanged.connect(
            self._save_selected_chat_model
        )
        reasoning_row.addLayout(reasoning_text, 1)
        reasoning_row.addWidget(
            self._chat_model_reasoning_effort_combo,
            0,
            Qt.AlignmentFlag.AlignVCenter,
        )
        response_layout.addLayout(stream_row)
        response_layout.addLayout(reasoning_row)
        form_layout.addWidget(response_panel)

        parameter_panel = SimpleCardWidget(form_content)
        parameter_layout = QVBoxLayout(parameter_panel)
        parameter_layout.setContentsMargins(16, 12, 16, 12)
        parameter_layout.setSpacing(10)

        temperature_layout = QHBoxLayout()
        self._chat_model_temperature_label = BodyLabel(
            t("settings.chat_model.temperature"),
            parameter_panel,
        )
        temperature_layout.addWidget(self._chat_model_temperature_label, 1)
        self._chat_model_temperature = DoubleSpinBox(parameter_panel)
        self._chat_model_temperature.setMinimumWidth(124)
        self._chat_model_temperature.setRange(0.0, 2.0)
        self._chat_model_temperature.setSingleStep(0.1)
        self._chat_model_temperature.setValue(0.7)
        self._chat_model_temperature.valueChanged.connect(self._save_selected_chat_model)
        temperature_layout.addWidget(self._chat_model_temperature)

        top_p_layout = QHBoxLayout()
        self._chat_model_top_p_label = BodyLabel("Top P", parameter_panel)
        top_p_layout.addWidget(self._chat_model_top_p_label, 1)
        self._chat_model_top_p = DoubleSpinBox(parameter_panel)
        self._chat_model_top_p.setMinimumWidth(124)
        self._chat_model_top_p.setRange(0.0, 1.0)
        self._chat_model_top_p.setSingleStep(0.05)
        self._chat_model_top_p.setValue(1.0)
        self._chat_model_top_p.valueChanged.connect(self._save_selected_chat_model)
        top_p_layout.addWidget(self._chat_model_top_p)

        token_layout = QHBoxLayout()
        self._chat_model_max_tokens_label = BodyLabel(
            t("settings.chat_model.max_tokens"),
            parameter_panel,
        )
        token_layout.addWidget(self._chat_model_max_tokens_label, 1)
        self._chat_model_max_tokens = SpinBox(parameter_panel)
        self._chat_model_max_tokens.setMinimumWidth(124)
        self._chat_model_max_tokens.setRange(1, 100000)
        self._chat_model_max_tokens.setValue(2048)
        self._chat_model_max_tokens.valueChanged.connect(self._save_selected_chat_model)
        token_layout.addWidget(self._chat_model_max_tokens)

        context_layout = QHBoxLayout()
        self._chat_model_context_count_label = BodyLabel(
            t("settings.chat_model.context_count"),
            parameter_panel,
        )
        context_layout.addWidget(self._chat_model_context_count_label, 1)
        self._chat_model_context_count = SpinBox(parameter_panel)
        self._chat_model_context_count.setMinimumWidth(124)
        self._chat_model_context_count.setRange(1, 200)
        self._chat_model_context_count.setValue(20)
        self._chat_model_context_count.valueChanged.connect(self._save_selected_chat_model)
        context_layout.addWidget(self._chat_model_context_count)

        parameter_layout.addLayout(temperature_layout)
        parameter_layout.addLayout(top_p_layout)
        parameter_layout.addLayout(token_layout)
        parameter_layout.addLayout(context_layout)
        form_layout.addWidget(parameter_panel)
        form_layout.addStretch(1)
        editor_layout.addWidget(self._chat_model_form_scroll, 1)

        editor_footer = QHBoxLayout()
        editor_footer.setContentsMargins(0, 4, 0, 0)
        self._chat_model_auto_save_label = CaptionLabel(
            t("settings.chat_model.auto_save"),
            editor,
        )
        editor_footer.addWidget(self._chat_model_auto_save_label)
        editor_footer.addStretch(1)
        self._copy_chat_model_button = PushButton(editor)
        self._copy_chat_model_button.setText(t("settings.chat_model.copy"))
        self._copy_chat_model_button.setIcon(FIF.COPY)
        self._copy_chat_model_button.clicked.connect(self._duplicate_selected_chat_model)
        self._delete_chat_model_button = PushButton(editor)
        self._delete_chat_model_button.setText(t("settings.chat_model.delete"))
        self._delete_chat_model_button.setIcon(FIF.DELETE)
        self._delete_chat_model_button.setMinimumWidth(96)
        self._delete_chat_model_button.clicked.connect(self._delete_selected_chat_model)
        editor_footer.addWidget(self._copy_chat_model_button)
        editor_footer.addWidget(self._delete_chat_model_button)
        editor_layout.addLayout(editor_footer)

        self._chat_model_editor_stack.addWidget(empty_editor)
        self._chat_model_editor_stack.addWidget(editor)
        self._chat_model_empty_editor = empty_editor
        self._chat_model_editor_form = editor
        layout.addWidget(library)
        layout.addWidget(self._chat_model_editor_stack, 1)
        page.layout.addWidget(workbench, 1)
        self._render_chat_model_library()
        self._show_empty_chat_model()
        return page

    def _render_chat_model_library(self) -> None:
        while self._chat_model_list_layout.count():
            item = self._chat_model_list_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().setParent(None)
                item.widget().deleteLater()
        self._chat_model_items.clear()

        for config in self._chat_models:
            item = ChatModelListItem(config)
            item.selected.connect(self._select_chat_model)
            config_id = str(config["id"])
            self._chat_model_items[config_id] = item
            self._chat_model_list_layout.addWidget(item)
        if not self._chat_models:
            empty_label = CaptionLabel(t("settings.chat_model.empty_list"))
            empty_label.setWordWrap(True)
            empty_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self._chat_model_list_layout.addWidget(empty_label)
        self._chat_model_list_layout.addStretch(1)
        self._chat_model_count_label.setText(
            t("settings.chat_model.count").format(count=len(self._chat_models))
        )

    def _select_chat_model(self, config_id: str | None) -> None:
        config = self._chat_model_by_id(config_id)
        if config is None:
            self._show_empty_chat_model()
            return

        self._selected_chat_model_id = config_id
        for item_id, item in self._chat_model_items.items():
            item.set_selected(item_id == config_id)
            item.set_active(item_id == self._active_chat_model_id)

        name = str(config["name"])
        provider = str(config["provider"])
        model = str(config["model"])
        self._chat_model_editor_title.setText(name)
        self._chat_model_editor_summary.setText(f"{provider} · {model}")
        self._sync_chat_model_editor(config)

        active = config_id == self._active_chat_model_id
        self._chat_model_active_badge.setVisible(active)
        self._activate_chat_model_button.setVisible(not active)
        self._chat_model_editor_stack.setCurrentWidget(self._chat_model_editor_form)

    def _show_empty_chat_model(self) -> None:
        self._selected_chat_model_id = None
        self._chat_model_editor_stack.setCurrentWidget(self._chat_model_empty_editor)

    def _activate_selected_chat_model(self) -> None:
        if self._selected_chat_model_id is None:
            return
        self._settings.set_active_chat_profile(self._selected_chat_model_id)

    def _add_chat_model(self) -> None:
        config_id = self._settings.create_chat_profile()
        self._select_chat_model(config_id)

    def _duplicate_selected_chat_model(self) -> None:
        if self._selected_chat_model_id is None:
            return
        config_id = self._settings.duplicate_chat_profile(self._selected_chat_model_id)
        self._select_chat_model(config_id)

    def _delete_selected_chat_model(self) -> None:
        config = self._chat_model_by_id(self._selected_chat_model_id)
        if config is None:
            return
        self._settings.delete_chat_profile(str(config["id"]))
        next_id = str(self._chat_models[0]["id"]) if self._chat_models else None
        self._select_chat_model(next_id)

    def _chat_model_by_id(
        self,
        config_id: str | None,
    ) -> dict[str, object] | None:
        return next(
            (config for config in self._chat_models if config["id"] == config_id),
            None,
        )

    def _sync_chat_model_editor(self, config: dict[str, object]) -> None:
        self._syncing_chat_model_editor = True
        try:
            self._chat_model_name_input.setText(str(config["name"]))
            provider_index = self._chat_model_provider_combo.findText(str(config["provider"]))
            self._chat_model_provider_combo.setCurrentIndex(max(0, provider_index))
            self._chat_model_base_url_input.setText(str(config["base_url"]))
            self._chat_model_identifier_input.setText(str(config["model"]))
            self._chat_model_api_key_input.setText(str(config["api_key"]))
            self._chat_model_stream_switch.setChecked(bool(config["stream"]))
            effort_index = self._chat_model_reasoning_effort_combo.findText(
                str(config["reasoning_effort"])
            )
            self._chat_model_reasoning_effort_combo.setCurrentIndex(max(0, effort_index))
            self._chat_model_temperature.setValue(float(config["temperature"]))
            self._chat_model_top_p.setValue(float(config["top_p"]))
            self._chat_model_max_tokens.setValue(int(config["max_tokens"]))
            self._chat_model_context_count.setValue(int(config["context_count"]))
        finally:
            self._syncing_chat_model_editor = False
        self._update_chat_model_final_url_hint()
        self._set_chat_model_connection_status("", "neutral")

    def _save_selected_chat_model(self, *_args: object) -> None:
        del _args
        if self._syncing_chat_model_editor or self._selected_chat_model_id is None:
            return
        self._settings.update_chat_profile(
            self._selected_chat_model_id,
            name=self._chat_model_name_input.text(),
            provider=self._chat_model_provider_combo.currentText(),
            base_url=self._chat_model_base_url_input.text(),
            model=self._chat_model_identifier_input.text(),
            api_key=self._chat_model_api_key_input.text(),
            stream=self._chat_model_stream_switch.isChecked(),
            reasoning=self._chat_model_reasoning_effort_combo.currentText() != "none",
            reasoning_effort=self._chat_model_reasoning_effort_combo.currentText(),
            temperature=self._chat_model_temperature.value(),
            top_p=self._chat_model_top_p.value(),
            max_tokens=self._chat_model_max_tokens.value(),
            context_count=self._chat_model_context_count.value(),
        )

    def _test_selected_chat_model_connection(self) -> None:
        if self._selected_chat_model_id is None:
            self._set_chat_model_connection_status(
                t("settings.chat_model.select_first"),
                "error",
            )
            return
        if (
            self._chat_connection_test_worker is not None
            and self._chat_connection_test_worker.isRunning()
        ):
            self._set_chat_model_connection_status(
                t("settings.chat_model.testing_status"),
                "neutral",
            )
            return

        provider = self._chat_model_provider_combo.currentText().strip()
        base_url = self._chat_model_base_url_input.text().strip()
        model = self._chat_model_identifier_input.text().strip()
        api_key = self._chat_model_api_key_input.text().strip()

        if not model:
            self._set_chat_model_connection_status(
                t("settings.chat_model.missing_model"),
                "error",
            )
            return
        if not api_key and not self._is_local_base_url(base_url):
            self._set_chat_model_connection_status(
                t("settings.chat_model.missing_api_key"),
                "error",
            )
            return

        self._save_selected_chat_model()
        request = ChatRequest(
            provider=provider,
            base_url=base_url,
            api_key=api_key,
            model=model,
            messages=[
                ChatMessage(
                    "user",
                    "Reply with exactly OK. This is a connection test.",
                )
            ],
            stream=False,
            reasoning=False,
            temperature=0.0,
            top_p=1.0,
            reasoning_effort=self._chat_model_reasoning_effort_combo.currentText(),
            max_tokens=16,
        )
        self._chat_model_test_button.setEnabled(False)
        self._chat_model_test_button.setText(t("settings.chat_model.testing"))
        self._set_chat_model_connection_status(
            t("settings.chat_model.testing_status"),
            "neutral",
        )

        worker = _ChatConnectionTestWorker(request, self)
        self._chat_connection_test_worker = worker
        worker.succeeded.connect(self._on_chat_connection_test_succeeded)
        worker.failed.connect(self._on_chat_connection_test_failed)
        worker.finished.connect(self._release_chat_connection_test_worker)
        worker.start()

    def _on_chat_connection_test_succeeded(self, response: str) -> None:
        preview = response.strip().replace("\n", " ")
        if len(preview) > 48:
            preview = f"{preview[:48]}..."
        message = (
            t("settings.chat_model.success")
            if not preview
            else t("settings.chat_model.success_preview").format(preview=preview)
        )
        self._set_chat_model_connection_status(message, "success")

    def _on_chat_connection_test_failed(self, message: str) -> None:
        self._set_chat_model_connection_status(
            message.strip() or t("settings.chat_model.failed"),
            "error",
        )

    def _release_chat_connection_test_worker(self) -> None:
        worker = self.sender()
        if worker is self._chat_connection_test_worker:
            self._chat_connection_test_worker = None
        self._chat_model_test_button.setEnabled(True)
        self._chat_model_test_button.setText(t("settings.chat_model.test"))
        if isinstance(worker, QThread):
            worker.deleteLater()

    def _set_chat_model_connection_status(self, text: str, level: str) -> None:
        if not hasattr(self, "_chat_model_connection_status"):
            return
        set_style_property(
            self._chat_model_connection_status,
            "status",
            level if level in {"success", "error"} else "neutral",
        )
        self._chat_model_connection_status.setText(text)
        self._chat_model_connection_status.setVisible(bool(text))

    @staticmethod
    def _is_local_base_url(base_url: str) -> bool:
        host = urlparse(base_url).hostname
        return host in {"localhost", "127.0.0.1", "::1"}

    def _update_chat_model_final_url_hint(self, *_args: object) -> None:
        del _args
        if not hasattr(self, "_chat_model_final_url_hint"):
            return
        base_url = self._chat_model_base_url_input.text().strip()
        provider = self._chat_model_provider_combo.currentText()
        if not base_url:
            self._chat_model_final_url_hint.clear()
            self._chat_model_final_url_hint.setVisible(False)
            return
        provider_key = provider.casefold()
        if "anthropic" in provider_key:
            normalized = ChatProviderClient._normalize_anthropic_base_url(base_url)
            final_url = f"{normalized}/v1/messages"
        elif "response" in provider_key:
            normalized = ChatProviderClient._normalize_openai_response_base_url(base_url)
            final_url = f"{normalized}/responses"
        else:
            normalized = ChatProviderClient._normalize_openai_base_url(base_url)
            final_url = f"{normalized}/chat/completions"
        self._chat_model_final_url_hint.setText(f"{final_url}")
        self._chat_model_final_url_hint.setVisible(True)

    def _on_chat_profiles_changed(self) -> None:
        selected_id = self._selected_chat_model_id
        self._chat_models = self._settings.chat_profiles_for_ui()
        self._active_chat_model_id = self._settings.settings.chat.active_profile_id
        self._render_chat_model_library()
        if self._chat_model_by_id(selected_id) is None:
            self._select_chat_model(str(self._chat_models[0]["id"]) if self._chat_models else None)
            return
        self._selected_chat_model_id = selected_id
        self._refresh_chat_model_selection_state()

    def _on_active_chat_model_changed(self, profile_id: object) -> None:
        self._active_chat_model_id = profile_id if isinstance(profile_id, str) else None
        self._refresh_chat_model_selection_state()

    def _refresh_chat_model_selection_state(self) -> None:
        for item_id, item in self._chat_model_items.items():
            item.set_selected(item_id == self._selected_chat_model_id)
            item.set_active(item_id == self._active_chat_model_id)
        config = self._chat_model_by_id(self._selected_chat_model_id)
        if config is None:
            return
        active = self._selected_chat_model_id == self._active_chat_model_id
        self._chat_model_editor_title.setText(str(config["name"]))
        self._chat_model_editor_summary.setText(f"{config['provider']} · {config['model']}")
        self._chat_model_active_badge.setVisible(active)
        self._activate_chat_model_button.setVisible(not active)
