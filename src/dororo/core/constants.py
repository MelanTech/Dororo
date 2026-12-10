"""Application-wide window constraints."""


class WindowConstants:
    """Desktop-pet window defaults and bounds."""

    DEFAULT_SIZE = 480
    MINIMUM_SIZE = 144
    MAXIMUM_SIZE = 960
    SCALE_STEP = 1.1
    MAX_WHEEL_STEPS = 3.0
    MIN_SCALE_PERCENT = 30
    MAX_SCALE_PERCENT = 200
    DEFAULT_SCALE_PERCENT = 100
    MIN_OPACITY_PERCENT = 0
    MAX_OPACITY_PERCENT = 100
    DEFAULT_OPACITY_PERCENT = 100
    STORED_POSITION_LIMIT = 100000
    FULLSCREEN_POLL_INTERVAL_MS = 1000


# Compatibility exports for integrations using the pre-refactor module.
from dororo.behavior.constants import (  # noqa: E402
    DockConstants,
    InputConstants,
    RandomWanderConstants,
    WindowAttachmentConstants,
)
from dororo.chat.constants import ChatClientConstants, ChatProfileConstants  # noqa: E402
from dororo.render.constants import AnimationConstants, DisplayConstants  # noqa: E402
from dororo.ui.constants import (  # noqa: E402
    ChatBubbleConstants,
    MarqueeConstants,
    SettingsWindowConstants,
    ToolbarConstants,
)

__all__ = [
    "AnimationConstants",
    "ChatBubbleConstants",
    "ChatClientConstants",
    "ChatProfileConstants",
    "DisplayConstants",
    "DockConstants",
    "InputConstants",
    "MarqueeConstants",
    "RandomWanderConstants",
    "SettingsWindowConstants",
    "ToolbarConstants",
    "WindowAttachmentConstants",
    "WindowConstants",
]
