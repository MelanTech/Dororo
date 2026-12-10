"""Role library and persona editor page."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

with redirect_stdout(StringIO()):
    from qfluentwidgets import (
        BodyLabel,
        CaptionLabel,
        LineEdit,
        PrimaryPushButton,
        PushButton,
        ScrollArea,
        SimpleCardWidget,
        StrongBodyLabel,
        TextEdit,
    )
    from qfluentwidgets import (
        FluentIcon as FIF,
    )

from dororo.i18n import t
from dororo.ui.settings.widgets import RoleListItem, SettingsPage


class RolesPageMixin:
    def _build_persona_page(self) -> SettingsPage:
        page = SettingsPage("persona")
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
        self._role_library_title = StrongBodyLabel(t("settings.role.library"), library)
        self._role_count_label = CaptionLabel(library)
        self._role_count_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        library_header.addWidget(self._role_library_title)
        library_header.addStretch(1)
        library_header.addWidget(self._role_count_label)
        library_layout.addLayout(library_header)

        self._new_role_button = PrimaryPushButton(library)
        self._new_role_button.setText(t("settings.role.new"))
        self._new_role_button.setIcon(FIF.ADD)
        self._new_role_button.clicked.connect(self._add_role)
        library_layout.addWidget(self._new_role_button)

        self._role_list_scroll = ScrollArea(library)
        self._role_list_scroll.setMinimumWidth(0)
        self._role_list_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self._role_list_scroll.setWidgetResizable(True)
        self._role_list_scroll.setFrameShape(ScrollArea.Shape.NoFrame)
        self._role_list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._role_list_content = QWidget(self._role_list_scroll)
        self._role_list_content.setMinimumWidth(0)
        self._role_list_content.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self._role_list_scroll.setWidget(self._role_list_content)
        self._role_list_layout = QVBoxLayout(self._role_list_content)
        self._role_list_layout.setContentsMargins(0, 0, 0, 0)
        self._role_list_layout.setSpacing(4)
        library_layout.addWidget(self._role_list_scroll, 1)

        library_footer = QHBoxLayout()
        library_footer.setContentsMargins(0, 0, 0, 0)
        self._import_role_button = PushButton(library)
        self._import_role_button.setText(t("settings.role.import"))
        self._import_role_button.setIcon(FIF.DOWNLOAD)
        self._export_role_button = PushButton(library)
        self._export_role_button.setText(t("settings.role.export"))
        self._export_role_button.setIcon(FIF.SHARE)
        library_footer.addWidget(self._import_role_button)
        library_footer.addWidget(self._export_role_button)
        library_layout.addLayout(library_footer)

        self._role_editor_stack = QStackedWidget(workbench)

        empty_editor = QWidget(self._role_editor_stack)
        empty_layout = QVBoxLayout(empty_editor)
        empty_layout.setContentsMargins(0, 0, 0, 0)
        empty_layout.setSpacing(10)
        empty_layout.addStretch(1)
        self._role_empty_title = StrongBodyLabel(
            t("settings.role.empty.title"),
            empty_editor,
        )
        self._role_empty_title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._role_empty_description = CaptionLabel(
            t("settings.role.empty.content"),
            empty_editor,
        )
        self._role_empty_description.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._create_first_role_button = PrimaryPushButton(empty_editor)
        self._create_first_role_button.setText(t("settings.role.new"))
        self._create_first_role_button.setIcon(FIF.ADD)
        self._create_first_role_button.clicked.connect(self._add_role)
        empty_layout.addWidget(self._role_empty_title)
        empty_layout.addWidget(self._role_empty_description)
        empty_layout.addSpacing(8)
        empty_layout.addWidget(
            self._create_first_role_button,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        empty_layout.addStretch(1)

        editor = QWidget(self._role_editor_stack)
        editor_layout = QVBoxLayout(editor)
        editor_layout.setContentsMargins(0, 2, 0, 0)
        editor_layout.setSpacing(12)

        editor_header = QHBoxLayout()
        title_layout = QVBoxLayout()
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(2)
        self._role_editor_title = StrongBodyLabel(editor)
        self._role_editor_summary = CaptionLabel(editor)
        self._role_editor_summary.setWordWrap(True)
        title_layout.addWidget(self._role_editor_title)
        title_layout.addWidget(self._role_editor_summary)

        self._role_active_badge = CaptionLabel(t("settings.role.active"), editor)
        self._role_active_badge.setObjectName("settingsActiveBadge")
        self._activate_role_button = PrimaryPushButton(editor)
        self._activate_role_button.setText(t("settings.role.activate"))
        self._activate_role_button.setIcon(FIF.PLAY)
        self._activate_role_button.clicked.connect(self._activate_selected_role)

        editor_header.addLayout(title_layout, 1)
        editor_header.addWidget(self._role_active_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        editor_header.addSpacing(6)
        editor_header.addWidget(self._activate_role_button, 0, Qt.AlignmentFlag.AlignVCenter)
        editor_layout.addLayout(editor_header)

        editor_layout.addSpacing(6)
        self._role_name_label = BodyLabel(t("settings.role.name"), editor)
        editor_layout.addWidget(self._role_name_label)
        self._role_name_input = LineEdit(editor)
        self._role_name_input.setPlaceholderText(t("settings.role.name.placeholder"))
        self._role_name_input.textChanged.connect(self._save_selected_role)
        editor_layout.addWidget(self._role_name_input)

        self._role_summary_label = BodyLabel(t("settings.role.summary"), editor)
        editor_layout.addWidget(self._role_summary_label)
        self._role_summary_input = LineEdit(editor)
        self._role_summary_input.setPlaceholderText(t("settings.role.summary.placeholder"))
        self._role_summary_input.textChanged.connect(self._save_selected_role)
        editor_layout.addWidget(self._role_summary_input)

        prompt_header = QHBoxLayout()
        prompt_header.setContentsMargins(0, 10, 0, 0)
        self._role_prompt_label = BodyLabel("System Prompt", editor)
        prompt_header.addWidget(self._role_prompt_label)
        prompt_header.addStretch(1)
        self._role_prompt_hint = CaptionLabel(t("settings.role.prompt_hint"), editor)
        prompt_header.addWidget(self._role_prompt_hint)
        editor_layout.addLayout(prompt_header)

        self._role_prompt_editor = TextEdit(editor)
        self._role_prompt_editor.setPlaceholderText(t("settings.role.prompt.placeholder"))
        self._role_prompt_editor.setMinimumHeight(180)
        self._role_prompt_editor.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self._role_prompt_editor.textChanged.connect(self._save_selected_role)
        editor_layout.addWidget(self._role_prompt_editor, 1)

        editor_footer = QHBoxLayout()
        editor_footer.setContentsMargins(0, 4, 0, 0)
        self._role_auto_save_label = CaptionLabel(t("settings.role.auto_save"), editor)
        editor_footer.addWidget(self._role_auto_save_label)
        editor_footer.addStretch(1)
        self._copy_role_button = PushButton(editor)
        self._copy_role_button.setText(t("settings.role.copy"))
        self._copy_role_button.setIcon(FIF.COPY)
        self._copy_role_button.clicked.connect(self._duplicate_selected_role)
        self._delete_role_button = PushButton(editor)
        self._delete_role_button.setText(t("settings.role.delete"))
        self._delete_role_button.setIcon(FIF.DELETE)
        self._delete_role_button.setMinimumWidth(96)
        self._delete_role_button.clicked.connect(self._delete_selected_role)
        editor_footer.addWidget(self._copy_role_button)
        editor_footer.addWidget(self._delete_role_button)
        editor_layout.addLayout(editor_footer)

        self._role_editor_stack.addWidget(empty_editor)
        self._role_editor_stack.addWidget(editor)
        self._role_empty_editor = empty_editor
        self._role_editor_form = editor
        layout.addWidget(library)
        layout.addWidget(self._role_editor_stack, 1)
        page.layout.addWidget(workbench, 1)
        self._render_role_library()
        self._show_empty_role()
        return page

    def _render_role_library(self) -> None:
        while self._role_list_layout.count():
            item = self._role_list_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().setParent(None)
                item.widget().deleteLater()
        self._role_items.clear()

        for role in self._roles:
            item = RoleListItem(role)
            item.selected.connect(self._select_role)
            self._role_items[str(role["id"])] = item
            self._role_list_layout.addWidget(item)
        if not self._roles:
            empty_label = CaptionLabel(t("settings.role.empty_list"))
            empty_label.setWordWrap(True)
            empty_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self._role_list_layout.addWidget(empty_label)
        self._role_list_layout.addStretch(1)
        self._role_count_label.setText(t("settings.role.count").format(count=len(self._roles)))

    def _select_role(self, role_id: str | None) -> None:
        role = self._role_by_id(role_id)
        if role is None:
            self._show_empty_role()
            return

        self._selected_role_id = role_id
        for item_id, item in self._role_items.items():
            item.set_selected(item_id == role_id)
            item.set_active(item_id == self._active_role_id)

        self._sync_role_editor(role)

        active = role_id == self._active_role_id
        self._role_active_badge.setVisible(active)
        self._activate_role_button.setEnabled(not active)
        self._activate_role_button.setText(
            t("settings.role.activate") if not active else t("settings.role.current")
        )
        self._delete_role_button.setEnabled(not bool(role["builtin"]))
        self._role_editor_stack.setCurrentWidget(self._role_editor_form)

    def _show_empty_role(self) -> None:
        self._selected_role_id = None
        self._role_editor_stack.setCurrentWidget(self._role_empty_editor)

    def _activate_selected_role(self) -> None:
        if self._selected_role_id is None:
            return
        self._settings.set_active_role(self._selected_role_id)

    def _add_role(self) -> None:
        role_id = self._settings.create_role()
        self._select_role(role_id)

    def _duplicate_selected_role(self) -> None:
        if self._selected_role_id is None:
            return
        role_id = self._settings.duplicate_role(self._selected_role_id)
        self._select_role(role_id)

    def _delete_selected_role(self) -> None:
        role = self._role_by_id(self._selected_role_id)
        if role is None or bool(role["builtin"]):
            return
        self._settings.delete_role(str(role["id"]))
        next_id = str(self._roles[0]["id"]) if self._roles else None
        self._select_role(next_id)

    def _role_by_id(self, role_id: str | None) -> dict[str, str | bool] | None:
        return next((role for role in self._roles if role["id"] == role_id), None)

    def _sync_role_editor(self, role: dict[str, str | bool]) -> None:
        self._syncing_role_editor = True
        try:
            self._role_editor_title.setText(str(role["name"]))
            self._role_editor_summary.setText(str(role["summary"]))
            self._role_name_input.setText(str(role["name"]))
            self._role_summary_input.setText(str(role["summary"]))
            self._role_prompt_editor.setText(str(role["prompt"]))
        finally:
            self._syncing_role_editor = False

    def _save_selected_role(self, *_args: object) -> None:
        del _args
        if self._syncing_role_editor or self._selected_role_id is None:
            return
        self._settings.update_role(
            self._selected_role_id,
            name=self._role_name_input.text(),
            summary=self._role_summary_input.text(),
            system_prompt=self._role_prompt_editor.toPlainText(),
        )

    def _on_roles_changed(self) -> None:
        selected_id = self._selected_role_id
        self._roles = self._settings.roles_for_ui()
        self._active_role_id = self._settings.settings.chat.active_role_id
        self._render_role_library()
        if self._role_by_id(selected_id) is None:
            self._select_role(str(self._roles[0]["id"]) if self._roles else None)
            return
        self._selected_role_id = selected_id
        self._refresh_role_selection_state()

    def _on_active_role_changed(self, role_id: object) -> None:
        self._active_role_id = role_id if isinstance(role_id, str) else None
        self._refresh_role_selection_state()

    def _refresh_role_selection_state(self) -> None:
        for item_id, item in self._role_items.items():
            item.set_selected(item_id == self._selected_role_id)
            item.set_active(item_id == self._active_role_id)
        role = self._role_by_id(self._selected_role_id)
        if role is None:
            return
        active = self._selected_role_id == self._active_role_id
        self._role_editor_title.setText(str(role["name"]))
        self._role_editor_summary.setText(str(role["summary"]))
        self._role_active_badge.setVisible(active)
        self._activate_role_button.setEnabled(not active)
        self._activate_role_button.setText(
            t("settings.role.activate") if not active else t("settings.role.current")
        )
        self._delete_role_button.setEnabled(not bool(role["builtin"]))
