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
    MIN_ISLAND_WIDTH_PT = 120
    MAX_ISLAND_WIDTH_PT = 480
    DEFAULT_ISLAND_WIDTH_PT = 226
    ISLAND_AUTO_WIDTH_GROWTH_PT = 94
    ISLAND_MIN_WIDTH_GROWTH_PT = 2
    MIN_ISLAND_EXPANDED_WIDTH_PT = MIN_ISLAND_WIDTH_PT + ISLAND_MIN_WIDTH_GROWTH_PT


def island_expanded_width_range(screen_width: int, collapsed_width: int) -> tuple[int, int]:
    """Return the effective expanded-width range in logical points."""
    maximum = screen_width * 3 // 5
    minimum = min(maximum, collapsed_width + WindowConstants.ISLAND_MIN_WIDTH_GROWTH_PT)
    return minimum, maximum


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
