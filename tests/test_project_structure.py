"""Architecture-level compatibility checks."""

from __future__ import annotations

import unittest

from dororo.behavior.constants import RandomWanderConstants
from dororo.core.constants import RandomWanderConstants as LegacyRandomWanderConstants
from dororo.i18n.catalogs.en_US import TRANSLATIONS as EN_US
from dororo.i18n.catalogs.zh_CN import TRANSLATIONS as ZH_CN
from dororo.resources import icon_path
from dororo.ui.styles import load_stylesheet


class ProjectStructureTests(unittest.TestCase):
    def test_translation_catalogs_have_matching_keys(self) -> None:
        self.assertEqual(set(EN_US), set(ZH_CN))

    def test_toolbar_icons_are_packaged_resources(self) -> None:
        for name in (
            "toolbar_pin.svg",
            "toolbar_interact.svg",
            "toolbar_chat.svg",
            "toolbar_settings.svg",
            "toolbar_exit.svg",
            "toolbar_send.svg",
            "toolbar_clear.svg",
            "toolbar_back.svg",
        ):
            self.assertTrue(icon_path(name).is_file(), name)

    def test_legacy_constant_imports_remain_compatible(self) -> None:
        self.assertIs(LegacyRandomWanderConstants, RandomWanderConstants)

    def test_qss_resources_are_packaged(self) -> None:
        for name in ("toolbar.qss", "chat_bubble.qss", "settings.qss", "main_window.qss"):
            self.assertTrue(load_stylesheet(name).strip(), name)


if __name__ == "__main__":
    unittest.main()
