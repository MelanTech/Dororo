"""Tests for fullscreen-driven pet visibility."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QCoreApplication, QObject

from dororo.ui.fullscreen_visibility import FullscreenVisibilityController


class FullscreenVisibilityControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self) -> None:
        self.state = {
            "enabled": True,
            "fullscreen": False,
            "visible": True,
            "shown": 0,
            "hidden": 0,
            "prepared": 0,
        }
        self.owner = QObject()
        self.controller = FullscreenVisibilityController(
            can_manage=lambda: True,
            enabled=lambda: self.state["enabled"],
            fullscreen_active=lambda: self.state["fullscreen"],
            pet_visible=lambda: self.state["visible"],
            show_pet=self._show,
            hide_pet=self._hide,
            before_hide=self._prepare_hide,
            parent=self.owner,
        )
        self.controller.stop()

    def _show(self) -> None:
        self.state["visible"] = True
        self.state["shown"] += 1

    def _hide(self) -> None:
        self.state["visible"] = False
        self.state["hidden"] += 1

    def _prepare_hide(self) -> None:
        self.state["prepared"] += 1

    def test_hides_and_restores_pet_around_fullscreen_window(self) -> None:
        self.state["fullscreen"] = True
        self.controller.poll()
        self.assertFalse(self.state["visible"])
        self.assertEqual(self.state["prepared"], 1)
        self.assertEqual(self.state["hidden"], 1)

        self.state["fullscreen"] = False
        self.controller.poll()
        self.assertTrue(self.state["visible"])
        self.assertEqual(self.state["shown"], 1)

    def test_explicit_reset_prevents_automatic_restore(self) -> None:
        self.state["fullscreen"] = True
        self.controller.poll()
        self.controller.reset()
        self.state["fullscreen"] = False
        self.controller.poll()
        self.assertEqual(self.state["shown"], 0)


if __name__ == "__main__":
    unittest.main()
