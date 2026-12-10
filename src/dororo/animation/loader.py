"""Load and validate versioned Dororo animation resources."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dororo.animation.types import (
    AnimationClip,
    AnimationEvent,
    AnimationGraph,
    AnimationPack,
    AnimationPhase,
    AnimationTrack,
    BlendMode,
    BlendSpacePoint,
    GraphLayer,
    GraphLayerType,
    GraphState,
    Interpolation,
    InterpolationType,
    Keyframe,
    PlaybackMode,
    TargetType,
    TrackTarget,
)

CLIP_FORMAT = "dororo.animation"
GRAPH_FORMAT = "dororo.animation-graph"
PACK_FORMAT = "dororo.animation-pack"
SUPPORTED_MAJOR_VERSION = 1
PHYSICS_OUTPUT_PREFIXES = ("Phy", "Physics")


class AnimationFormatError(ValueError):
    """Raised when an animation document is malformed or unsupported."""


def load_clip(path: Path) -> AnimationClip:
    """Load one ``*.doroanim.json`` file."""
    return parse_clip(_read_json(path), source=str(path))


def parse_clip(document: dict[str, Any], *, source: str = "<memory>") -> AnimationClip:
    """Parse one animation clip from an already decoded JSON document."""
    _validate_header(document, CLIP_FORMAT, source)
    clip_id = _required_string(document, "id", source)
    duration = _non_negative_number(document.get("duration"), f"{source}.duration")

    playback = _mapping(document.get("playback", {}), f"{source}.playback")
    fade = _mapping(document.get("fade", {}), f"{source}.fade")
    try:
        playback_mode = PlaybackMode(playback.get("mode", PlaybackMode.ONCE.value))
    except ValueError as error:
        raise AnimationFormatError(f"{source}.playback.mode: unsupported mode") from error
    hold_end = _boolean(playback.get("hold_end", False), f"{source}.playback.hold_end")
    fade_in = _non_negative_number(fade.get("in", 0.0), f"{source}.fade.in")
    fade_out = _non_negative_number(fade.get("out", 0.0), f"{source}.fade.out")

    raw_tracks = _list(document.get("tracks"), f"{source}.tracks")
    tracks = tuple(
        _parse_track(raw_track, f"{source}.tracks[{index}]", duration)
        for index, raw_track in enumerate(raw_tracks)
    )
    raw_events = _list(document.get("events", []), f"{source}.events")
    events = tuple(
        _parse_event(raw_event, f"{source}.events[{index}]", duration)
        for index, raw_event in enumerate(raw_events)
    )
    metadata = dict(_mapping(document.get("metadata", {}), f"{source}.metadata"))

    return AnimationClip(
        id=clip_id,
        duration=duration,
        playback=playback_mode,
        hold_end=hold_end,
        fade_in=fade_in,
        fade_out=fade_out,
        tracks=tracks,
        events=events,
        metadata=metadata,
    )


def load_graph(path: Path) -> AnimationGraph:
    """Load one graph containing state-machine layers."""
    document = _read_json(path)
    source = str(path)
    _validate_header(document, GRAPH_FORMAT, source)
    graph_id = _required_string(document, "id", source)
    raw_layers = _list(document.get("layers"), f"{source}.layers")
    layers: list[GraphLayer] = []

    for index, raw_layer in enumerate(raw_layers):
        layer_source = f"{source}.layers[{index}]"
        layer = _mapping(raw_layer, layer_source)
        layer_id = _required_string(layer, "id", layer_source)
        try:
            layer_type = GraphLayerType(layer.get("type", GraphLayerType.STATE_MACHINE.value))
        except ValueError as error:
            raise AnimationFormatError(f"{layer_source}: unsupported layer type") from error
        raw_blend = layer.get("blend")
        try:
            blend = BlendMode(raw_blend) if raw_blend is not None else None
        except ValueError as error:
            raise AnimationFormatError(f"{layer_source}: unsupported blend mode") from error
        states: dict[str, GraphState] = {}
        initial: str | None = None
        clip_id: str | None = None
        points: tuple[BlendSpacePoint, ...] = ()
        if layer_type is GraphLayerType.STATE_MACHINE:
            raw_states = _mapping(layer.get("states"), f"{layer_source}.states")
            for state_id, raw_state in raw_states.items():
                state_source = f"{layer_source}.states.{state_id}"
                state = _mapping(raw_state, state_source)
                states[state_id] = GraphState(
                    clip=_required_string(state, "clip", state_source),
                    speed=_positive_number(state.get("speed", 1.0), f"{state_source}.speed"),
                )
            initial = _required_string(layer, "initial", layer_source)
            if initial not in states:
                raise AnimationFormatError(f"{layer_source}.initial: unknown state {initial!r}")
        elif layer_type in {GraphLayerType.CLIP, GraphLayerType.ONE_SHOT}:
            clip_id = _required_string(layer, "clip", layer_source)
        else:
            raw_points = _list(layer.get("points"), f"{layer_source}.points")
            points = tuple(
                _parse_blend_point(point, f"{layer_source}.points[{point_index}]")
                for point_index, point in enumerate(raw_points)
            )
            if not points:
                raise AnimationFormatError(f"{layer_source}.points: cannot be empty")
        layers.append(
            GraphLayer(
                id=layer_id,
                type=layer_type,
                priority=_integer(layer.get("priority", index), f"{layer_source}.priority"),
                transition=_non_negative_number(
                    layer.get("transition", 0.0), f"{layer_source}.transition"
                ),
                blend=blend,
                weight=_unit_number(layer.get("weight", 1.0), f"{layer_source}.weight"),
                initial=initial,
                states=states,
                clip=clip_id,
                speed=_positive_number(layer.get("speed", 1.0), f"{layer_source}.speed"),
                points=points,
            )
        )

    if len({layer.id for layer in layers}) != len(layers):
        raise AnimationFormatError(f"{source}.layers: layer IDs must be unique")
    return AnimationGraph(id=graph_id, layers=tuple(layers))


def load_pack(path: Path) -> AnimationPack:
    """Load a manifest, all referenced clips, and its optional graph."""
    document = _read_json(path)
    source = str(path)
    _validate_header(document, PACK_FORMAT, source)
    root = path.resolve().parent
    raw_clips = _mapping(document.get("clips"), f"{source}.clips")
    clips: dict[str, AnimationClip] = {}
    for clip_id, relative_path in raw_clips.items():
        if not isinstance(relative_path, str) or not relative_path:
            raise AnimationFormatError(f"{source}.clips.{clip_id}: expected path string")
        clip_path = _resolve_member(root, relative_path, f"{source}.clips.{clip_id}")
        clip = load_clip(clip_path)
        if clip.id != clip_id:
            raise AnimationFormatError(
                f"{clip_path}.id: expected manifest ID {clip_id!r}, got {clip.id!r}"
            )
        clips[clip_id] = clip

    graph: AnimationGraph | None = None
    graph_path = document.get("graph")
    if graph_path is not None:
        if not isinstance(graph_path, str) or not graph_path:
            raise AnimationFormatError(f"{source}.graph: expected path string")
        graph = load_graph(_resolve_member(root, graph_path, f"{source}.graph"))
        for layer in graph.layers:
            for state_id, state in layer.states.items():
                if state.clip not in clips:
                    raise AnimationFormatError(
                        f"{source}: graph state {layer.id}.{state_id} references "
                        f"unknown clip {state.clip!r}"
                    )
            referenced_clips = [point.clip for point in layer.points]
            if layer.clip is not None:
                referenced_clips.append(layer.clip)
            for clip_id in referenced_clips:
                if clip_id not in clips:
                    raise AnimationFormatError(
                        f"{source}: graph layer {layer.id} references unknown clip {clip_id!r}"
                    )
    return AnimationPack(clips=clips, graph=graph)


def validate_clip_targets(
    clip: AnimationClip,
    *,
    parameter_ids: set[str],
    parameter_groups: set[str],
    part_ids: set[str],
) -> list[str]:
    """Return model-specific validation errors for one clip."""
    errors: list[str] = []
    transform_ids = {"offset_x", "offset_y", "rotation", "scale_x", "scale_y"}
    for index, track in enumerate(clip.tracks):
        target = track.target
        prefix = f"{clip.id}.tracks[{index}]"
        if target.type is TargetType.PARAMETER:
            if target.id not in parameter_ids:
                errors.append(f"{prefix}: unknown parameter {target.id!r}")
            if target.id.startswith(PHYSICS_OUTPUT_PREFIXES):
                errors.append(f"{prefix}: physics output parameters cannot be animated")
        elif target.type is TargetType.PARAMETER_GROUP:
            if target.id not in parameter_groups:
                errors.append(f"{prefix}: unknown parameter group {target.id!r}")
        elif target.type is TargetType.PART_OPACITY and target.id not in part_ids:
            errors.append(f"{prefix}: unknown part {target.id!r}")
        elif target.type is TargetType.MODEL_TRANSFORM and target.id not in transform_ids:
            errors.append(f"{prefix}: unknown model transform {target.id!r}")
    return errors


def _parse_track(raw_track: Any, source: str, duration: float) -> AnimationTrack:
    track = _mapping(raw_track, source)
    raw_target = _mapping(track.get("target"), f"{source}.target")
    try:
        target_type = TargetType(_required_string(raw_target, "type", f"{source}.target"))
    except ValueError as error:
        raise AnimationFormatError(f"{source}.target.type: unsupported target") from error
    target = TrackTarget(
        type=target_type,
        id=_required_string(raw_target, "id", f"{source}.target"),
    )
    try:
        phase = AnimationPhase(track.get("phase", AnimationPhase.PRE_PHYSICS.value))
        blend = BlendMode(track.get("blend", BlendMode.OVERRIDE.value))
    except ValueError as error:
        raise AnimationFormatError(f"{source}: unsupported phase or blend mode") from error

    raw_keys = _list(track.get("keys"), f"{source}.keys")
    if not raw_keys:
        raise AnimationFormatError(f"{source}.keys: at least one keyframe is required")
    keys = tuple(
        _parse_keyframe(raw_key, f"{source}.keys[{index}]", duration)
        for index, raw_key in enumerate(raw_keys)
    )
    times = [key.time for key in keys]
    if times != sorted(times) or len(set(times)) != len(times):
        raise AnimationFormatError(f"{source}.keys: timestamps must be strictly increasing")
    fade_in = _optional_non_negative_number(track.get("fade_in"), f"{source}.fade_in")
    fade_out = _optional_non_negative_number(track.get("fade_out"), f"{source}.fade_out")
    return AnimationTrack(
        target=target,
        phase=phase,
        blend=blend,
        keys=keys,
        fade_in=fade_in,
        fade_out=fade_out,
    )


def _parse_keyframe(raw_key: Any, source: str, duration: float) -> Keyframe:
    key = _mapping(raw_key, source)
    timestamp = _non_negative_number(key.get("time"), f"{source}.time")
    if timestamp > duration:
        raise AnimationFormatError(f"{source}.time: exceeds clip duration {duration}")
    value = _number(key.get("value"), f"{source}.value")
    raw_interpolation = _mapping(key.get("interpolation", {}), f"{source}.interpolation")
    try:
        interpolation_type = InterpolationType(
            raw_interpolation.get("type", InterpolationType.LINEAR.value)
        )
    except ValueError as error:
        raise AnimationFormatError(f"{source}.interpolation.type: unsupported type") from error

    control1 = _optional_point(raw_interpolation.get("control1"), f"{source}.control1")
    control2 = _optional_point(raw_interpolation.get("control2"), f"{source}.control2")
    if interpolation_type is InterpolationType.CUBIC_BEZIER:
        if control1 is None or control2 is None:
            raise AnimationFormatError(
                f"{source}.interpolation: cubic_bezier requires both control points"
            )
    elif control1 is not None or control2 is not None:
        raise AnimationFormatError(f"{source}.interpolation: control points require cubic_bezier")
    return Keyframe(
        time=timestamp,
        value=value,
        interpolation=Interpolation(interpolation_type, control1, control2),
    )


def _parse_event(raw_event: Any, source: str, duration: float) -> AnimationEvent:
    event = _mapping(raw_event, source)
    timestamp = _non_negative_number(event.get("time"), f"{source}.time")
    if timestamp > duration:
        raise AnimationFormatError(f"{source}.time: exceeds clip duration {duration}")
    payload = dict(_mapping(event.get("payload", {}), f"{source}.payload"))
    return AnimationEvent(
        time=timestamp,
        name=_required_string(event, "name", source),
        payload=payload,
    )


def _parse_blend_point(raw_point: Any, source: str) -> BlendSpacePoint:
    point = _mapping(raw_point, source)
    position = _optional_point(point.get("position"), f"{source}.position")
    if position is None:
        raise AnimationFormatError(f"{source}.position: expected a two-number point")
    return BlendSpacePoint(
        position=position,
        clip=_required_string(point, "clip", source),
    )


def _validate_header(document: dict[str, Any], expected_format: str, source: str) -> None:
    if document.get("format") != expected_format:
        raise AnimationFormatError(f"{source}.format: expected {expected_format!r}")
    version = _required_string(document, "version", source)
    try:
        major = int(version.split(".", 1)[0])
    except ValueError as error:
        raise AnimationFormatError(f"{source}.version: invalid version {version!r}") from error
    if major != SUPPORTED_MAJOR_VERSION:
        raise AnimationFormatError(f"{source}.version: unsupported major version {major}")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise AnimationFormatError(f"Could not load animation resource {path}: {error}") from error
    if not isinstance(document, dict):
        raise AnimationFormatError(f"{path}: expected a JSON object")
    return document


def _resolve_member(root: Path, relative_path: str, source: str) -> Path:
    member = (root / relative_path).resolve()
    if member != root and root not in member.parents:
        raise AnimationFormatError(f"{source}: path escapes animation pack directory")
    return member


def _mapping(value: Any, source: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AnimationFormatError(f"{source}: expected an object")
    return value


def _list(value: Any, source: str) -> list[Any]:
    if not isinstance(value, list):
        raise AnimationFormatError(f"{source}: expected an array")
    return value


def _required_string(mapping: dict[str, Any], key: str, source: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value:
        raise AnimationFormatError(f"{source}.{key}: expected a non-empty string")
    return value


def _number(value: Any, source: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AnimationFormatError(f"{source}: expected a number")
    return float(value)


def _non_negative_number(value: Any, source: str) -> float:
    number = _number(value, source)
    if number < 0:
        raise AnimationFormatError(f"{source}: expected a non-negative number")
    return number


def _positive_number(value: Any, source: str) -> float:
    number = _number(value, source)
    if number <= 0:
        raise AnimationFormatError(f"{source}: expected a positive number")
    return number


def _unit_number(value: Any, source: str) -> float:
    number = _number(value, source)
    if not 0.0 <= number <= 1.0:
        raise AnimationFormatError(f"{source}: expected a number between 0 and 1")
    return number


def _optional_non_negative_number(value: Any, source: str) -> float | None:
    return None if value is None else _non_negative_number(value, source)


def _boolean(value: Any, source: str) -> bool:
    if not isinstance(value, bool):
        raise AnimationFormatError(f"{source}: expected a boolean")
    return value


def _integer(value: Any, source: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise AnimationFormatError(f"{source}: expected an integer")
    return value


def _optional_point(value: Any, source: str) -> tuple[float, float] | None:
    if value is None:
        return None
    point = _list(value, source)
    if len(point) != 2:
        raise AnimationFormatError(f"{source}: expected a two-number point")
    return (_number(point[0], f"{source}[0]"), _number(point[1], f"{source}[1]"))
