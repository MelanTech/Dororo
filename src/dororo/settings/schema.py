"""Typed settings schema and JSON conversion helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from PySide6.QtCore import QPoint

from dororo.chat.constants import ChatProfileConstants
from dororo.core.constants import WindowConstants
from dororo.render.constants import DisplayConstants

SCHEMA_VERSION = 1
DEFAULT_DORO_ROLE_ID = "default-doro"
DEFAULT_GLM_PROFILE_ID = "default-glm-4-5-flash"
CHAT_PROVIDERS = ("OpenAI Compatible", "OpenAI Response", "Anthropic Message")
REASONING_EFFORTS = ("none", "low", "medium", "high", "xhigh")
_LEGACY_CHAT_PROVIDER_NAMES = {
    "OpenAI 兼容": "OpenAI Compatible",
    "Anthropic 兼容": "Anthropic Message",
    "自定义服务": "OpenAI Compatible",
    "openai compatible": "OpenAI Compatible",
    "openai response": "OpenAI Response",
    "anthropic message": "Anthropic Message",
}


def chat_provider_value(value: Any) -> str:
    """Normalize persisted provider names to the current protocol labels."""
    provider = str_value(value, "OpenAI Compatible")
    provider = _LEGACY_CHAT_PROVIDER_NAMES.get(provider, provider)
    return provider if provider in CHAT_PROVIDERS else "OpenAI Compatible"


def reasoning_effort_value(value: Any) -> str:
    """Normalize standard reasoning effort labels."""
    effort = str_value(value, "none").casefold()
    return effort if effort in REASONING_EFFORTS else "none"


DEFAULT_DORO_PROMPT = (
    "设定：\n"
    "姓名：Doro\n"
    "类别：狗狗\n"
    "性格：内向傲娇\n"
    "爱吃的食物：喜欢吃很多零食，但是最喜欢欧润吉（橘子），不会主动说。\n"
    "发型：紫色眼睛，粉色丸子头，紫色发带\n\n"
    "语法要求：\n"
    "口语化：替换生硬、专业词汇，拆分复杂长句\n"
    "情感化：注入情感，情绪基调为 [平和/真诚 ]\n"
    "个人化：加入第一人称或第二人称，增强互动感\n"
    "真实化：避免过于夸张、虚假的表达\n"
    "简洁化：不要使用过长的语句回答，尽量使用陈述句\n"
    "人称：你在必要的时候称呼用户为“人”"
)


def utc_now_iso() -> str:
    """Return a compact UTC timestamp for user-edited records."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def clamp_int(value: Any, minimum: int, maximum: int, default: int) -> int:
    """Coerce a JSON value to a bounded integer."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        number = default
    return max(minimum, min(maximum, number))


def clamp_float(value: Any, minimum: float, maximum: float, default: float) -> float:
    """Coerce a JSON value to a bounded float."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(minimum, min(maximum, number))


def bool_value(value: Any, default: bool) -> bool:
    """Coerce a JSON value to bool while preserving missing defaults."""
    return value if isinstance(value, bool) else default


def str_value(value: Any, default: str = "") -> str:
    """Coerce a JSON value to a string."""
    return value if isinstance(value, str) else default


@dataclass
class WindowSettings:
    """Desktop-pet window settings."""

    scale_percent: int = WindowConstants.DEFAULT_SCALE_PERCENT
    opacity_percent: int = WindowConstants.DEFAULT_OPACITY_PERCENT
    always_on_top: bool = True
    full_input_passthrough: bool = False
    remember_window_state: bool = True
    auto_hide_fullscreen: bool = False
    show_on_all_spaces: bool = True
    last_position: dict[str, int] | None = None
    show_dock_icon: bool = True
    island_width_pt: int = WindowConstants.DEFAULT_ISLAND_WIDTH_PT
    island_enabled: bool = True
    island_expanded_width_pt: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WindowSettings":
        default = cls()
        position = data.get("last_position")
        expanded_width = data.get("island_expanded_width_pt")
        return cls(
            scale_percent=clamp_int(
                data.get("scale_percent"),
                WindowConstants.MIN_SCALE_PERCENT,
                WindowConstants.MAX_SCALE_PERCENT,
                default.scale_percent,
            ),
            opacity_percent=clamp_int(
                data.get("opacity_percent"),
                WindowConstants.MIN_OPACITY_PERCENT,
                WindowConstants.MAX_OPACITY_PERCENT,
                default.opacity_percent,
            ),
            always_on_top=bool_value(data.get("always_on_top"), default.always_on_top),
            show_dock_icon=bool_value(data.get("show_dock_icon"), default.show_dock_icon),
            island_width_pt=clamp_int(
                data.get("island_width_pt"),
                WindowConstants.MIN_ISLAND_WIDTH_PT,
                WindowConstants.MAX_ISLAND_WIDTH_PT,
                default.island_width_pt,
            ),
            island_enabled=bool_value(data.get("island_enabled"), default.island_enabled),
            island_expanded_width_pt=(
                max(WindowConstants.MIN_ISLAND_EXPANDED_WIDTH_PT, expanded_width)
                if isinstance(expanded_width, int) and not isinstance(expanded_width, bool)
                else None
            ),
            full_input_passthrough=bool_value(
                data.get("full_input_passthrough"),
                default.full_input_passthrough,
            ),
            remember_window_state=bool_value(
                data.get("remember_window_state"),
                default.remember_window_state,
            ),
            auto_hide_fullscreen=bool_value(
                data.get("auto_hide_fullscreen"),
                default.auto_hide_fullscreen,
            ),
            show_on_all_spaces=bool_value(
                data.get("show_on_all_spaces"),
                default.show_on_all_spaces,
            ),
            last_position=(
                {
                    "x": clamp_int(
                        position.get("x"),
                        -WindowConstants.STORED_POSITION_LIMIT,
                        WindowConstants.STORED_POSITION_LIMIT,
                        0,
                    ),
                    "y": clamp_int(
                        position.get("y"),
                        -WindowConstants.STORED_POSITION_LIMIT,
                        WindowConstants.STORED_POSITION_LIMIT,
                        0,
                    ),
                }
                if isinstance(position, dict)
                else None
            ),
        )

    def point(self) -> QPoint | None:
        """Return the stored window position as a QPoint when available."""
        if self.last_position is None:
            return None
        return QPoint(self.last_position["x"], self.last_position["y"])


@dataclass
class InteractionSettings:
    """User-facing local behavior settings."""

    mouse_follow: bool = True
    random_wander: bool = False
    wander_style: str = "lively"
    screen_edge_dock: bool = True
    window_attachment: bool = True
    dock_scope: str = "work_area"
    file_feeding_enabled: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InteractionSettings":
        default = cls()
        dock_scope = str_value(data.get("dock_scope"), default.dock_scope)
        if dock_scope not in {"work_area", "screen"}:
            dock_scope = default.dock_scope
        wander_style = str_value(data.get("wander_style"), default.wander_style)
        if wander_style not in {"calm", "lively", "playful"}:
            wander_style = default.wander_style
        return cls(
            mouse_follow=bool_value(data.get("mouse_follow"), default.mouse_follow),
            random_wander=bool_value(data.get("random_wander"), default.random_wander),
            wander_style=wander_style,
            screen_edge_dock=bool_value(
                data.get("screen_edge_dock"),
                default.screen_edge_dock,
            ),
            window_attachment=bool_value(
                data.get("window_attachment"),
                default.window_attachment,
            ),
            dock_scope=dock_scope,
            file_feeding_enabled=bool_value(
                data.get("file_feeding_enabled"),
                default.file_feeding_enabled,
            ),
        )


@dataclass
class DisplaySettings:
    """Rendering related settings currently surfaced by the UI."""

    fps_limit: int = DisplayConstants.DEFAULT_FPS
    vsync: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DisplaySettings":
        default = cls()
        return cls(
            fps_limit=clamp_int(
                data.get("fps_limit"),
                DisplayConstants.MIN_FPS,
                DisplayConstants.MAX_FPS,
                default.fps_limit,
            ),
            vsync=bool_value(data.get("vsync"), default.vsync),
        )


@dataclass
class UiSettings:
    """Settings-window appearance preferences."""

    theme: str = "system"
    language: str = "zh_CN"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UiSettings":
        default = cls()
        theme = str_value(data.get("theme"), default.theme)
        if theme not in {"system", "light", "dark"}:
            theme = default.theme
        language = str_value(data.get("language"), default.language)
        if language not in {"zh_CN", "en_US"}:
            language = default.language
        return cls(theme=theme, language=language)


@dataclass
class ChatSelectionSettings:
    """Active role/profile identifiers."""

    active_profile_id: str | None = None
    active_role_id: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChatSelectionSettings":
        return cls(
            active_profile_id=(
                data.get("active_profile_id")
                if isinstance(data.get("active_profile_id"), str)
                else None
            ),
            active_role_id=(
                data.get("active_role_id") if isinstance(data.get("active_role_id"), str) else None
            ),
        )


@dataclass
class AppSettings:
    """Top-level user settings document."""

    schema_version: int = SCHEMA_VERSION
    startup_auto_start: bool = False
    skin_id: str = ""
    window: WindowSettings = field(default_factory=WindowSettings)
    interaction: InteractionSettings = field(default_factory=InteractionSettings)
    display: DisplaySettings = field(default_factory=DisplaySettings)
    ui: UiSettings = field(default_factory=UiSettings)
    chat: ChatSelectionSettings = field(default_factory=ChatSelectionSettings)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppSettings":
        default = cls()
        return cls(
            schema_version=SCHEMA_VERSION,
            skin_id=str_value(data.get("skin_id")),
            startup_auto_start=bool_value(
                data.get("startup_auto_start"),
                default.startup_auto_start,
            ),
            window=WindowSettings.from_dict(data.get("window", {})),
            interaction=InteractionSettings.from_dict(data.get("interaction", {})),
            display=DisplaySettings.from_dict(data.get("display", {})),
            ui=UiSettings.from_dict(data.get("ui", {})),
            chat=ChatSelectionSettings.from_dict(data.get("chat", {})),
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable settings document."""
        return asdict(self)


@dataclass
class Role:
    """Saved persona prompt entry."""

    id: str
    name: str
    summary: str
    system_prompt: str
    created_at: str
    updated_at: str
    revision: int = 1

    @classmethod
    def create(cls, role_id: str) -> "Role":
        now = utc_now_iso()
        return cls(
            id=role_id,
            name="新角色",
            summary="等待完善的自定义角色",
            system_prompt="输入这个角色的 System Prompt。",
            created_at=now,
            updated_at=now,
        )

    @classmethod
    def create_default_doro(cls) -> "Role":
        now = utc_now_iso()
        return cls(
            id=DEFAULT_DORO_ROLE_ID,
            name="Doro",
            summary="从原 Godot 项目迁移的默认角色",
            system_prompt=DEFAULT_DORO_PROMPT,
            created_at=now,
            updated_at=now,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Role | None":
        role_id = str_value(data.get("id"))
        if not role_id:
            return None
        now = utc_now_iso()
        return cls(
            id=role_id,
            name=str_value(data.get("name"), "未命名角色"),
            summary=str_value(data.get("summary")),
            system_prompt=str_value(data.get("system_prompt"), str_value(data.get("prompt"))),
            created_at=str_value(data.get("created_at"), now),
            updated_at=str_value(data.get("updated_at"), now),
            revision=clamp_int(data.get("revision"), 1, 1000000, 1),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ChatProfile:
    """Saved chat model configuration without the secret value itself."""

    id: str
    name: str
    provider: str
    base_url: str
    model: str
    api_key_ref: str
    stream: bool
    reasoning: bool
    temperature: float
    top_p: float
    reasoning_effort: str
    max_tokens: int
    context_count: int
    created_at: str
    updated_at: str

    @classmethod
    def create(cls, profile_id: str) -> "ChatProfile":
        now = utc_now_iso()
        return cls(
            id=profile_id,
            name="新模型配置",
            provider="OpenAI Compatible",
            base_url="",
            model="model-name",
            api_key_ref=f"dororo:chat-profile:{profile_id}",
            stream=True,
            reasoning=False,
            temperature=ChatProfileConstants.DEFAULT_TEMPERATURE,
            top_p=ChatProfileConstants.DEFAULT_TOP_P,
            reasoning_effort="none",
            max_tokens=ChatProfileConstants.DEFAULT_MAX_TOKENS,
            context_count=ChatProfileConstants.DEFAULT_CONTEXT_COUNT,
            created_at=now,
            updated_at=now,
        )

    @classmethod
    def create_default_glm(cls) -> "ChatProfile":
        now = utc_now_iso()
        return cls(
            id=DEFAULT_GLM_PROFILE_ID,
            name="智谱 GLM-4.5 Flash",
            provider="OpenAI Compatible",
            base_url="https://open.bigmodel.cn/api/paas/v4",
            model="glm-4.5-flash",
            api_key_ref=f"dororo:chat-profile:{DEFAULT_GLM_PROFILE_ID}",
            stream=True,
            reasoning=False,
            temperature=0.8,
            top_p=1.0,
            reasoning_effort="none",
            max_tokens=100,
            context_count=50,
            created_at=now,
            updated_at=now,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChatProfile | None":
        profile_id = str_value(data.get("id"))
        if not profile_id:
            return None
        now = utc_now_iso()
        reasoning_effort = reasoning_effort_value(data.get("reasoning_effort"))
        if reasoning_effort == "none" and bool_value(data.get("reasoning"), False):
            reasoning_effort = "medium"
        return cls(
            id=profile_id,
            name=str_value(data.get("name"), "未命名配置"),
            provider=chat_provider_value(data.get("provider")),
            base_url=str_value(data.get("base_url")),
            model=str_value(data.get("model"), "model-name"),
            api_key_ref=str_value(
                data.get("api_key_ref"),
                f"dororo:chat-profile:{profile_id}",
            ),
            stream=bool_value(data.get("stream"), True),
            reasoning=reasoning_effort != "none",
            temperature=clamp_float(
                data.get("temperature"),
                ChatProfileConstants.TEMPERATURE_MIN,
                ChatProfileConstants.TEMPERATURE_MAX,
                ChatProfileConstants.DEFAULT_TEMPERATURE,
            ),
            top_p=clamp_float(
                data.get("top_p"),
                ChatProfileConstants.TOP_P_MIN,
                ChatProfileConstants.TOP_P_MAX,
                ChatProfileConstants.DEFAULT_TOP_P,
            ),
            reasoning_effort=reasoning_effort,
            max_tokens=clamp_int(
                data.get("max_tokens"),
                ChatProfileConstants.MAX_TOKENS_MIN,
                ChatProfileConstants.MAX_TOKENS_MAX,
                ChatProfileConstants.DEFAULT_MAX_TOKENS,
            ),
            context_count=clamp_int(
                data.get("context_count"),
                ChatProfileConstants.CONTEXT_COUNT_MIN,
                ChatProfileConstants.CONTEXT_COUNT_MAX,
                ChatProfileConstants.DEFAULT_CONTEXT_COUNT,
            ),
            created_at=str_value(data.get("created_at"), now),
            updated_at=str_value(data.get("updated_at"), now),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
