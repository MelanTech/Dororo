"""Native window-layer and Space-switch integration for window attachment."""

from __future__ import annotations

import sys
from typing import Protocol

from PySide6.QtWidgets import QWidget


class WindowAttachmentNative(Protocol):
    """Platform operations that must stay outside the attachment behavior."""

    def set_active(self, active: bool) -> None:
        """Enable or disable window-attachment-specific native observation."""

    def consume_space_change(self) -> bool:
        """Return whether an active macOS Space switch was observed."""

    def set_target_occluded(self, target_window_id: int, occluded: bool) -> None:
        """Match the pet window level to the target visibility state."""

    def set_always_on_top(self, enabled: bool) -> None:
        """Update the level restored after temporary target occlusion."""

    def restore_window_level(self) -> None:
        """Restore the user's preferred window level when needed."""


class UnsupportedWindowAttachmentNative:
    """No-op implementation used outside platforms with native support."""

    def set_active(self, active: bool) -> None:
        del active

    def consume_space_change(self) -> bool:
        return False

    def set_target_occluded(self, target_window_id: int, occluded: bool) -> None:
        del target_window_id, occluded

    def set_always_on_top(self, enabled: bool) -> None:
        del enabled

    def restore_window_level(self) -> None:
        return


class MacOSWindowAttachmentNative:
    """Keep an attached pet aligned with macOS window stacking and Spaces."""

    def __init__(self, window: QWidget) -> None:
        self._window = window
        self._active = False
        self._space_change_pending = False
        self._space_observer = None
        self._sunk = False
        self._always_on_top = True

    def set_active(self, active: bool) -> None:
        self._active = active
        if active:
            self._register_space_observer()

    def consume_space_change(self) -> bool:
        if not self._space_change_pending:
            return False
        self._space_change_pending = False
        return True

    def set_target_occluded(self, target_window_id: int, occluded: bool) -> None:
        if occluded:
            if self._sunk:
                return
            native_window = self._native_window()
            if native_window is None:
                return
            from AppKit import NSNormalWindowLevel, NSWindowAbove

            native_window.setLevel_(NSNormalWindowLevel)
            native_window.orderWindow_relativeTo_(NSWindowAbove, target_window_id)
            self._sunk = True
            return
        self.restore_window_level()

    def set_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = enabled
        if self._sunk:
            return
        self._set_preferred_level()

    def restore_window_level(self) -> None:
        if not self._sunk:
            return
        self._sunk = False
        self._set_preferred_level()

    def _register_space_observer(self) -> None:
        if self._space_observer is not None:
            return

        from AppKit import NSWorkspace, NSWorkspaceActiveSpaceDidChangeNotification
        from Foundation import NSOperationQueue

        workspace = NSWorkspace.sharedWorkspace()
        self._space_observer = (
            workspace.notificationCenter().addObserverForName_object_queue_usingBlock_(
                NSWorkspaceActiveSpaceDidChangeNotification,
                None,
                NSOperationQueue.mainQueue(),
                self._on_active_space_changed,
            )
        )

    def _on_active_space_changed(self, _notification) -> None:
        del _notification
        if not self._active:
            return
        native_window = self._native_window()
        if native_window is not None:
            native_window.setAlphaValue_(0.0)
        self._space_change_pending = True

    def _set_preferred_level(self) -> None:
        native_window = self._native_window()
        if native_window is None:
            return

        from AppKit import NSFloatingWindowLevel, NSNormalWindowLevel

        native_window.setLevel_(
            NSFloatingWindowLevel if self._always_on_top else NSNormalWindowLevel
        )

    def _native_window(self):
        try:
            import objc

            view = objc.objc_object(c_void_p=int(self._window.winId()))
            return view.window()
        except Exception:
            return None


def create_window_attachment_native(window: QWidget) -> WindowAttachmentNative:
    """Create the narrow platform adapter needed by external-window attachment."""
    if sys.platform == "darwin":
        return MacOSWindowAttachmentNative(window)
    return UnsupportedWindowAttachmentNative()
