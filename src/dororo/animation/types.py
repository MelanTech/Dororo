"""Typed definitions for Dororo animation clips and graphs."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TargetType(str, Enum):
    """Kinds of values that an animation track can drive."""

    PARAMETER = "parameter"
    PARAMETER_GROUP = "parameter_group"
    PART_OPACITY = "part_opacity"
    MODEL_TRANSFORM = "model_transform"


class AnimationPhase(str, Enum):
    """Point in the Cubism update at which a sampled value is applied."""

    PRE_PHYSICS = "pre_physics"
    POST_PHYSICS = "post_physics"


class BlendMode(str, Enum):
    """How a track combines with values produced by lower layers."""

    OVERRIDE = "override"
    ADD = "add"
    MULTIPLY = "multiply"


class InterpolationType(str, Enum):
    """Supported interpolation modes between adjacent keyframes."""

    LINEAR = "linear"
    HOLD = "hold"
    JUMP = "jump"
    CUBIC_BEZIER = "cubic_bezier"


class PlaybackMode(str, Enum):
    """How clip-local time behaves after reaching the duration."""

    ONCE = "once"
    LOOP = "loop"
    PING_PONG = "ping_pong"


class GraphLayerType(str, Enum):
    """Supported orchestration node types."""

    STATE_MACHINE = "state_machine"
    CLIP = "clip"
    ONE_SHOT = "one_shot"
    BLEND_SPACE_2D = "blend_space_2d"


@dataclass(frozen=True)
class Interpolation:
    """Interpolation attached to the segment starting at a keyframe."""

    type: InterpolationType = InterpolationType.LINEAR
    control1: tuple[float, float] | None = None
    control2: tuple[float, float] | None = None


@dataclass(frozen=True)
class Keyframe:
    """One scalar sample and the interpolation leading to the next sample."""

    time: float
    value: float
    interpolation: Interpolation = field(default_factory=Interpolation)


@dataclass(frozen=True)
class TrackTarget:
    """Typed destination of an animation track."""

    type: TargetType
    id: str


@dataclass(frozen=True)
class AnimationTrack:
    """One scalar animation curve."""

    target: TrackTarget
    phase: AnimationPhase
    blend: BlendMode
    keys: tuple[Keyframe, ...]
    fade_in: float | None = None
    fade_out: float | None = None


@dataclass(frozen=True)
class AnimationEvent:
    """Discrete payload emitted when playback crosses a timestamp."""

    time: float
    name: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnimationClip:
    """Versioned, runtime-independent animation clip."""

    id: str
    duration: float
    playback: PlaybackMode
    hold_end: bool
    fade_in: float
    fade_out: float
    tracks: tuple[AnimationTrack, ...]
    events: tuple[AnimationEvent, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GraphState:
    """A state-machine state backed by one clip."""

    clip: str
    speed: float = 1.0


@dataclass(frozen=True)
class BlendSpacePoint:
    """One clip sample positioned in a two-dimensional blend space."""

    position: tuple[float, float]
    clip: str


@dataclass(frozen=True)
class GraphLayer:
    """A named state-machine, clip, one-shot, or blend-space layer."""

    id: str
    type: GraphLayerType
    priority: int
    transition: float
    blend: BlendMode | None = None
    weight: float = 1.0
    initial: str | None = None
    states: dict[str, GraphState] = field(default_factory=dict)
    clip: str | None = None
    speed: float = 1.0
    points: tuple[BlendSpacePoint, ...] = ()


@dataclass(frozen=True)
class AnimationGraph:
    """Top-level orchestration graph referencing clips by stable ID."""

    id: str
    layers: tuple[GraphLayer, ...]


@dataclass(frozen=True)
class AnimationPack:
    """Loaded animation resources and their optional orchestration graph."""

    clips: dict[str, AnimationClip]
    graph: AnimationGraph | None = None


@dataclass(frozen=True)
class ParameterMetadata:
    """Model limits used to initialize and clamp mixed parameter values."""

    minimum: float
    maximum: float
    default: float


@dataclass
class AnimationFrame:
    """Final values produced for one rendered frame."""

    pre_parameters: dict[str, float] = field(default_factory=dict)
    post_parameters: dict[str, float] = field(default_factory=dict)
    pre_parts: dict[str, float] = field(default_factory=dict)
    post_parts: dict[str, float] = field(default_factory=dict)
    pre_transforms: dict[str, float] = field(default_factory=dict)
    post_transforms: dict[str, float] = field(default_factory=dict)
    events: list[AnimationEvent] = field(default_factory=list)
