"""macOS application activation policy."""

from __future__ import annotations

import sys

from PySide6.QtCore import QTimer

_REGULAR = 0
_ACCESSORY = 1
_FOCUS_TRANSITION_MS = 250


def set_dock_icon_visible(visible: bool) -> bool:
    """Set whether the application appears in the Dock and app switcher."""
    if sys.platform != "darwin":
        return False
    try:
        from AppKit import NSApplication

        application = NSApplication.sharedApplication()
        policy = _REGULAR if visible else _ACCESSORY
        if application.activationPolicy() == policy:
            return True
        was_active = application.isActive()
        key_window = application.keyWindow() if was_active else None
        applied = bool(application.setActivationPolicy_(policy))
    except Exception:
        return False
    if applied and was_active:
        try:
            if key_window is not None and policy == _ACCESSORY:
                _restore_focus_after_demotion(application, key_window)
            application.activateIgnoringOtherApps_(True)
        except Exception:
            pass
    return applied


def _restore_focus_after_demotion(application, window) -> None:
    from AppKit import NSApplicationDidResignActiveNotification
    from Foundation import NSNotificationCenter

    center = NSNotificationCenter.defaultCenter()
    observer = None

    def stop_observing() -> None:
        nonlocal observer
        if observer is not None:
            center.removeObserver_(observer)
            observer = None

    def restore() -> None:
        if (
            application.activationPolicy() == _ACCESSORY
            and not application.isActive()
            and window.isVisible()
        ):
            application.activateIgnoringOtherApps_(True)
            window.makeKeyAndOrderFront_(None)

    def on_resign(_notification) -> None:
        stop_observing()
        # Let AppKit finish its delayed foreground handoff before requesting focus.
        QTimer.singleShot(0, restore)

    observer = center.addObserverForName_object_queue_usingBlock_(
        NSApplicationDidResignActiveNotification, application, None, on_resign
    )
    QTimer.singleShot(_FOCUS_TRANSITION_MS, stop_observing)


def dock_icon_visible() -> bool | None:
    """Return the effective Dock visibility, or None if unavailable."""
    if sys.platform != "darwin":
        return None
    try:
        from AppKit import NSApplication

        return NSApplication.sharedApplication().activationPolicy() == _REGULAR
    except Exception:
        return None
