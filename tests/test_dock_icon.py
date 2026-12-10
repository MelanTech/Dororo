"""Exercise the AppKit focus handoff without a running window server."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from dororo.platform.dock_icon import set_dock_icon_visible


class DockIconFocusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.application = Mock()
        self.application.activationPolicy.return_value = 0
        self.application.isActive.return_value = True
        self.window = self.application.keyWindow.return_value
        self.window.isVisible.return_value = True
        self.center = Mock()
        self.timer = Mock()
        appkit = SimpleNamespace(
            NSApplication=SimpleNamespace(sharedApplication=lambda: self.application),
            NSApplicationDidResignActiveNotification="didResign",
        )
        foundation = SimpleNamespace(
            NSNotificationCenter=SimpleNamespace(defaultCenter=lambda: self.center),
        )
        for patcher in (
            patch.dict("sys.modules", AppKit=appkit, Foundation=foundation),
            patch("dororo.platform.dock_icon.sys.platform", "darwin"),
            patch("dororo.platform.dock_icon.QTimer", self.timer),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_recovers_the_original_key_window_after_delayed_deactivation(self) -> None:
        self.assertTrue(set_dock_icon_visible(False))
        self.application.setActivationPolicy_.assert_called_once_with(1)
        self.application.activateIgnoringOtherApps_.assert_called_once_with(True)
        self.window.makeKeyAndOrderFront_.assert_not_called()

        self.application.activationPolicy.return_value = 1
        self.application.isActive.return_value = False
        args = self.center.addObserverForName_object_queue_usingBlock_.call_args.args
        args[-1](None)
        self.center.removeObserver_.assert_called_once()
        self.window.makeKeyAndOrderFront_.assert_not_called()

        delay, restore = self.timer.singleShot.call_args.args
        self.assertEqual(delay, 0)
        restore()
        self.assertEqual(self.application.activateIgnoringOtherApps_.call_count, 2)
        self.window.makeKeyAndOrderFront_.assert_called_once_with(None)

    def test_demotion_keeps_a_background_application_in_the_background(self) -> None:
        self.application.isActive.return_value = False

        self.assertTrue(set_dock_icon_visible(False))

        self.application.setActivationPolicy_.assert_called_once_with(1)
        self.application.activateIgnoringOtherApps_.assert_not_called()
        self.center.addObserverForName_object_queue_usingBlock_.assert_not_called()

    def test_observer_expires_if_the_policy_change_leaves_the_app_active(self) -> None:
        self.assertTrue(set_dock_icon_visible(False))

        delay, expire = self.timer.singleShot.call_args.args
        self.assertGreater(delay, 0)
        expire()

        observer = self.center.addObserverForName_object_queue_usingBlock_.return_value
        self.center.removeObserver_.assert_called_once_with(observer)
        self.application.activateIgnoringOtherApps_.assert_called_once_with(True)
        self.window.makeKeyAndOrderFront_.assert_not_called()
