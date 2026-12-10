"""Factories and synchronization helpers shared by settings pages."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO

from PySide6.QtCore import Qt

with redirect_stdout(StringIO()):
    from qfluentwidgets import (
        BodyLabel,
        ComboBox,
        DoubleSpinBox,
        LineEdit,
        PasswordLineEdit,
        SettingCard,
        SettingCardGroup,
        Slider,
        SpinBox,
        SwitchSettingCard,
    )

from dororo.i18n import t
from dororo.ui.settings.widgets import ControlSettingCard


class SettingsUiHelpersMixin:
    @staticmethod
    def _switch_card(icon, title: str, content: str, checked: bool) -> SwitchSettingCard:
        card = SwitchSettingCard(icon, title, content)
        card.setChecked(checked)

        def update_text(value: bool) -> None:
            card.switchButton.setText(
                t("settings.switch.on") if value else t("settings.switch.off")
            )

        card.checkedChanged.connect(update_text)
        update_text(checked)
        return card

    @staticmethod
    def _set_switch_checked(card: SwitchSettingCard, enabled: bool) -> None:
        if card.isChecked() == enabled:
            card.switchButton.setText(
                t("settings.switch.on") if enabled else t("settings.switch.off")
            )
            return
        card.blockSignals(True)
        card.setChecked(enabled)
        card.blockSignals(False)
        card.switchButton.setText(t("settings.switch.on") if enabled else t("settings.switch.off"))

    @staticmethod
    def _set_combo_index(combo: ComboBox, index: int) -> None:
        if combo.currentIndex() == index:
            return
        combo.blockSignals(True)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)

    @staticmethod
    def _set_combo_items(combo: ComboBox, items: list[str]) -> None:
        index = combo.currentIndex()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        combo.setCurrentIndex(max(0, min(index, len(items) - 1)))
        combo.blockSignals(False)

    @staticmethod
    def _set_card_text(card: SettingCard, title_key: str, content_key: str | None) -> None:
        card.setTitle(t(title_key))
        if content_key is not None:
            card.setContent(t(content_key))

    @staticmethod
    def _set_group_title(group: SettingCardGroup, title_key: str) -> None:
        group.titleLabel.setText(t(title_key))

    @staticmethod
    def _set_slider_value(
        slider: Slider,
        label: BodyLabel,
        value: int,
        suffix: str,
    ) -> None:
        if slider.value() == value:
            label.setText(f"{value}{suffix}")
            slider.update()
            return
        slider.setValue(value)
        label.setText(f"{value}{suffix}")
        slider.update()

    @staticmethod
    def _combo_card(
        icon,
        title: str,
        content: str,
        items: list[str],
    ) -> tuple[ControlSettingCard, ComboBox]:
        card = ControlSettingCard(icon, title, content)
        combo = ComboBox(card)
        combo.addItems(items)
        card.set_control(combo, 190)
        return card, combo

    @staticmethod
    def _line_card(
        icon,
        title: str,
        content: str,
        placeholder: str,
    ) -> tuple[ControlSettingCard, LineEdit]:
        card = ControlSettingCard(icon, title, content)
        line_edit = LineEdit(card)
        line_edit.setPlaceholderText(placeholder)
        line_edit.setClearButtonEnabled(True)
        card.set_control(line_edit, 320)
        return card, line_edit

    @staticmethod
    def _password_card(
        icon,
        title: str,
        content: str,
        placeholder: str,
    ) -> tuple[ControlSettingCard, PasswordLineEdit]:
        card = ControlSettingCard(icon, title, content)
        line_edit = PasswordLineEdit(card)
        line_edit.setPlaceholderText(placeholder)
        card.set_control(line_edit, 320)
        return card, line_edit

    @staticmethod
    def _spin_card(
        icon,
        title: str,
        content: str,
        minimum: int,
        maximum: int,
        value: int,
    ) -> tuple[ControlSettingCard, SpinBox]:
        card = ControlSettingCard(icon, title, content)
        spin_box = SpinBox(card)
        spin_box.setRange(minimum, maximum)
        spin_box.setValue(value)
        card.set_control(spin_box, 130)
        return card, spin_box

    @staticmethod
    def _double_spin_card(
        icon,
        title: str,
        content: str,
        minimum: float,
        maximum: float,
        value: float,
        step: float,
    ) -> tuple[ControlSettingCard, DoubleSpinBox]:
        card = ControlSettingCard(icon, title, content)
        spin_box = DoubleSpinBox(card)
        spin_box.setRange(minimum, maximum)
        spin_box.setSingleStep(step)
        spin_box.setValue(value)
        card.set_control(spin_box, 130)
        return card, spin_box

    @staticmethod
    def _slider_card(
        icon,
        title: str,
        content: str,
        minimum: int,
        maximum: int,
        value: int,
        suffix: str,
    ) -> tuple[ControlSettingCard, Slider, BodyLabel]:
        card = ControlSettingCard(icon, title, content)
        slider = Slider(Qt.Orientation.Horizontal, card)
        slider.setRange(minimum, maximum)
        slider.setValue(value)
        slider.setMinimumWidth(220)
        label = BodyLabel(f"{value}{suffix}", card)
        label.setMinimumWidth(62)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        slider.valueChanged.connect(lambda current: label.setText(f"{current}{suffix}"))
        card.hBoxLayout.addWidget(label, 0, Qt.AlignmentFlag.AlignRight)
        card.hBoxLayout.addSpacing(8)
        card.hBoxLayout.addWidget(slider, 0, Qt.AlignmentFlag.AlignRight)
        card.hBoxLayout.addSpacing(16)
        return card, slider, label

    @staticmethod
    def _value_card(
        icon,
        title: str,
        content: str,
        value: str,
    ) -> ControlSettingCard:
        card = ControlSettingCard(icon, title, content)
        label = BodyLabel(value, card)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        card.set_control(label, 80)
        return card
