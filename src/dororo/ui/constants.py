"""Settings, toolbar, marquee, and chat-bubble layout values."""


class SettingsWindowConstants:
    """Settings window geometry and navigation sizing."""

    DEFAULT_WIDTH = 980
    DEFAULT_HEIGHT = 700
    MIN_WIDTH = 840
    MIN_HEIGHT = 600
    NAVIGATION_WIDTH = 184


class MarqueeConstants:
    """Scrolling single-line label tuning for list items."""

    INTERVAL_MS = 35
    STEP_PX = 1
    GAP_PX = 32


class ToolbarConstants:
    """Floating toolbar scale and layout tuning."""

    REFERENCE_WINDOW_WIDTH = 480
    MIN_SCALE = 0.38
    MAX_SCALE = 1.5
    BASE_WIDTH = 300
    BASE_HEIGHT = 58
    BASE_BUTTON_HEIGHT = 46
    BASE_FONT_SIZE = 16
    MIN_HEIGHT = 38
    MIN_BUTTON_HEIGHT = 20
    MIN_FONT_SIZE = 11
    HORIZONTAL_PADDING = 10
    MIN_HORIZONTAL_PADDING = 3
    VERTICAL_PADDING = 6
    MIN_VERTICAL_PADDING = 2
    BUTTON_SPACING = 6
    BASE_MENU_WIDTH = 140
    BASE_MENU_ROW_HEIGHT = 42
    BASE_MENU_FONT_SIZE = 16
    MENU_ROW_SPACING = 3
    MIN_WIDTH = 120
    MIN_MENU_WIDTH = 90
    MIN_MENU_ROW_HEIGHT = 25
    MENU_PADDING = 7
    MIN_MENU_PADDING = 3
    BASE_INDICATOR_SIZE = 20
    MIN_INDICATOR_SIZE = 13
    HORIZONTAL_MARGIN = 16
    VERTICAL_MARGIN = 16
    CHAT_HORIZONTAL_PADDING = 8
    CHAT_BUTTON_SPACING = 5
    BASE_CHAT_BUTTON_SIZE = 34
    MIN_CHAT_BUTTON_SIZE = 20
    BASE_CHAT_ICON_SIZE = 22
    MIN_CHAT_ICON_SIZE = 14
    BASE_BUTTON_ICON_SIZE = 24
    MIN_BUTTON_ICON_SIZE = 14


class ChatBubbleConstants:
    """Floating quick-chat bubble layout and dock-follow tuning."""

    DEFAULT_WIDTH = 360
    DEFAULT_HEIGHT = 120
    MIN_WIDTH = 260
    MIN_HEIGHT = 82
    AUTO_MAX_HEIGHT = 160
    FREE_MARGIN = 14
    DOCK_OVERLAP_RATIO = 0.5
    MAX_UNBOUNDED_SIZE = 16777215
