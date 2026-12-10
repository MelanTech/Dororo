"""Chat client and profile limits."""


class ChatClientConstants:
    """Provider SDK request tuning and reasoning budgets."""

    REQUEST_TIMEOUT_SECONDS = 60.0
    MAX_RETRIES = 1
    WORKER_CANCEL_WAIT_MS = 800
    DEFAULT_THINKING_EFFORT = "medium"
    THINKING_BUDGETS = {
        "low": 1024,
        "medium": 4096,
        "high": 8192,
        "xhigh": 16384,
    }


class ChatProfileConstants:
    """Chat model parameter ranges and defaults."""

    TEMPERATURE_MIN = 0.0
    TEMPERATURE_MAX = 2.0
    DEFAULT_TEMPERATURE = 0.7
    TOP_P_MIN = 0.0
    TOP_P_MAX = 1.0
    DEFAULT_TOP_P = 1.0
    MAX_TOKENS_MIN = 1
    MAX_TOKENS_MAX = 100000
    DEFAULT_MAX_TOKENS = 2048
    CONTEXT_COUNT_MIN = 1
    CONTEXT_COUNT_MAX = 200
    DEFAULT_CONTEXT_COUNT = 20
