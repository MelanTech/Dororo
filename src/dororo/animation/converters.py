"""Offline converters from Cubism resources to Dororo animation documents."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from dororo.animation.loader import (
    CLIP_FORMAT,
    GRAPH_FORMAT,
    PACK_FORMAT,
    AnimationFormatError,
    parse_clip,
)

FORMAT_VERSION = "1.0"
DEFAULT_EXPRESSION_FADE_SECONDS = 0.5
EXPRESSION_ALIASES = {
    "highlightoff": "highlight_off",
    "runningoff": "running_off",
    "speechless": "silence",
    "stareye": "eye_star",
    "tongueout": "tongue_out",
}


def convert_motion3(
    document: dict[str, Any],
    clip_id: str,
    *,
    source_file: str | None = None,
) -> dict[str, Any]:
    """Convert one Cubism Motion3 document into a DoroAnim clip document."""
    if document.get("Version") != 3:
        raise AnimationFormatError("motion3.Version: only Cubism Motion3 is supported")
    meta = _mapping(document.get("Meta"), "motion3.Meta")
    duration = _number(meta.get("Duration"), "motion3.Meta.Duration")
    tracks: list[dict[str, Any]] = []
    for index, raw_curve in enumerate(_list(document.get("Curves"), "motion3.Curves")):
        curve = _mapping(raw_curve, f"motion3.Curves[{index}]")
        target_type, target_id = _convert_motion_target(curve, index)
        track: dict[str, Any] = {
            "target": {"type": target_type, "id": target_id},
            "phase": "pre_physics",
            "blend": "override",
            "keys": _convert_segments(
                _list(curve.get("Segments"), f"motion3.Curves[{index}].Segments"),
                f"motion3.Curves[{index}].Segments",
            ),
        }
        if "FadeInTime" in curve:
            track["fade_in"] = _number(curve["FadeInTime"], f"motion3.Curves[{index}].FadeInTime")
        if "FadeOutTime" in curve:
            track["fade_out"] = _number(
                curve["FadeOutTime"], f"motion3.Curves[{index}].FadeOutTime"
            )
        tracks.append(track)

    events = []
    for index, raw_event in enumerate(document.get("UserData", [])):
        event = _mapping(raw_event, f"motion3.UserData[{index}]")
        events.append(
            {
                "time": _number(event.get("Time"), f"motion3.UserData[{index}].Time"),
                "name": str(event.get("Value", "")),
                "payload": {},
            }
        )

    result = {
        "$schema": "https://dororo.dev/schemas/doroanim-v1.json",
        "format": CLIP_FORMAT,
        "version": FORMAT_VERSION,
        "id": clip_id,
        "duration": duration,
        "playback": {
            "mode": "loop" if meta.get("Loop", False) else "once",
            "hold_end": False,
        },
        "fade": {
            "in": _optional_number(meta.get("FadeInTime"), 0.0),
            "out": _optional_number(meta.get("FadeOutTime"), 0.0),
        },
        "tracks": tracks,
        "events": events,
        "metadata": _metadata("cubism-motion3", source_file),
    }
    parse_clip(result)
    return result


def convert_expression3(
    document: dict[str, Any],
    clip_id: str,
    *,
    source_file: str | None = None,
) -> dict[str, Any]:
    """Convert one Cubism Expression3 document into a held DoroAnim clip."""
    if document.get("Type") != "Live2D Expression":
        raise AnimationFormatError("exp3.Type: expected 'Live2D Expression'")
    blend_modes = {
        "Add": "add",
        "Multiply": "multiply",
        "Overwrite": "override",
    }
    tracks = []
    for index, raw_parameter in enumerate(_list(document.get("Parameters", []), "exp3.Parameters")):
        parameter = _mapping(raw_parameter, f"exp3.Parameters[{index}]")
        blend = parameter.get("Blend", "Add")
        if blend not in blend_modes:
            raise AnimationFormatError(
                f"exp3.Parameters[{index}].Blend: unsupported mode {blend!r}"
            )
        tracks.append(
            {
                "target": {
                    "type": "parameter",
                    "id": _string(parameter.get("Id"), f"exp3.Parameters[{index}].Id"),
                },
                "phase": "pre_physics",
                "blend": blend_modes[blend],
                "keys": [
                    {
                        "time": 0.0,
                        "value": _number(parameter.get("Value"), f"exp3.Parameters[{index}].Value"),
                        "interpolation": {"type": "hold"},
                    }
                ],
            }
        )
    result = {
        "$schema": "https://dororo.dev/schemas/doroanim-v1.json",
        "format": CLIP_FORMAT,
        "version": FORMAT_VERSION,
        "id": clip_id,
        "duration": 0.0,
        "playback": {"mode": "once", "hold_end": True},
        "fade": {
            "in": _optional_number(document.get("FadeInTime"), DEFAULT_EXPRESSION_FADE_SECONDS),
            "out": _optional_number(document.get("FadeOutTime"), DEFAULT_EXPRESSION_FADE_SECONDS),
        },
        "tracks": tracks,
        "events": [],
        "metadata": _metadata("cubism-expression3", source_file),
    }
    parse_clip(result)
    return result


def convert_godot_export(
    document: dict[str, Any],
    output_root: Path,
) -> dict[str, str]:
    """Convert a Godot Headless export into DoroAnim clips."""
    if document.get("format") != "dororo.godot-animation-export":
        raise AnimationFormatError("Godot export has an unsupported format")
    clips: dict[str, str] = {}
    animations = _list(document.get("animations"), "godot.animations")
    for index, raw_animation in enumerate(animations):
        source = f"godot.animations[{index}]"
        animation = _mapping(raw_animation, source)
        source_path = _string(animation.get("source"), f"{source}.source")
        source_parts = Path(source_path.removeprefix("res://")).parts
        category = _slug(source_parts[-2] if len(source_parts) > 1 else "misc")
        resource_name = animation.get("name")
        fallback_name = Path(source_path).stem
        name = resource_name if isinstance(resource_name, str) and resource_name else fallback_name
        slug = _slug(name)
        clip_id, relative_output = _godot_clip_destination(category, slug)
        if clip_id in clips:
            raise AnimationFormatError(f"Duplicate Godot animation ID {clip_id!r}")
        clip_document = _convert_godot_animation(animation, clip_id, category, slug)
        if clip_id == "motion.run":
            mouth_clip = _extract_movement_mouth_clip(clip_document)
            mouth_path = Path("clips") / "control" / "movement_mouth_open.doroanim.json"
            _write_json(output_root / mouth_path, mouth_clip)
            clips["control.movement_mouth_open"] = mouth_path.as_posix()
        _write_json(output_root / relative_output, clip_document)
        clips[clip_id] = relative_output.as_posix()
    return clips


def convert_model_animations(
    model_path: Path,
    output_root: Path,
    *,
    godot_export_path: Path | None = None,
) -> Path:
    """Convert animations associated with one model and write a complete pack."""
    _prepare_output_root(output_root)
    model_document = _read_json(model_path)
    references = _mapping(model_document.get("FileReferences"), "model3.FileReferences")
    clips: dict[str, str] = {}
    expression_states: dict[str, dict[str, Any]] = {}
    motion_states: dict[str, dict[str, Any]] = {}
    has_godot_clips = godot_export_path is not None

    expressions = _list(references.get("Expressions", []), "model3.Expressions")
    for expression in expressions:
        entry = _mapping(expression, "model3.Expression")
        name = _string(entry.get("Name"), "model3.Expression.Name")
        relative_source = _string(entry.get("File"), "model3.Expression.File")
        source_path = model_path.parent / relative_source
        source_slug = _slug(name)
        slug = EXPRESSION_ALIASES.get(source_slug, source_slug)
        clip_id = f"expression.{slug}"
        relative_output = Path("clips") / "expression" / f"{slug}.doroanim.json"
        _write_json(
            output_root / relative_output,
            convert_expression3(
                _read_json(source_path),
                clip_id,
                source_file=relative_source,
            ),
        )
        clips[clip_id] = relative_output.as_posix()
        expression_states[slug] = {"clip": clip_id}

    motion_paths = sorted(model_path.parent.rglob("*.motion3.json"))
    if not has_godot_clips:
        for source_path in motion_paths:
            name = source_path.name.removesuffix(".motion3.json")
            slug = _slug(name)
            clip_id = f"motion.{slug}"
            if clip_id in clips:
                raise AnimationFormatError(f"Duplicate converted animation ID {clip_id!r}")
            relative_output = Path("clips") / "motion" / f"{slug}.doroanim.json"
            _write_json(
                output_root / relative_output,
                convert_motion3(
                    _read_json(source_path),
                    clip_id,
                    source_file=source_path.relative_to(model_path.parent).as_posix(),
                ),
            )
            clips[clip_id] = relative_output.as_posix()
            state_id = "run" if slug == "walk" else slug
            motion_states[state_id] = {"clip": clip_id}

    if godot_export_path is not None:
        godot_document = _read_json(godot_export_path)
        godot_clips = convert_godot_export(godot_document, output_root)
        clips.update(godot_clips)
        _write_json(
            output_root / "migration-report.json",
            {
                "format": "dororo.animation-migration-report",
                "version": FORMAT_VERSION,
                "sources": {
                    "cubism_clips": len(expressions) + len(motion_paths),
                    "godot_clips": len(godot_document.get("animations", [])),
                },
                "emitted_clips": len(clips),
                "deduplicated": [
                    "motion.idle",
                    "motion.run",
                    "expression.amaze",
                    "expression.bag",
                    "expression.doubt",
                    "expression.eye_star",
                    "expression.silence",
                    "expression.sullen",
                    "expression.sunglasses",
                ],
                "approximated": [
                    {
                        "feature": "godot_blend_space_2d",
                        "replacement": "regular_grid_bilinear_weighting",
                    }
                ],
                "unsupported": [
                    {
                        "graph_state": "Chew",
                        "reason": "missing source animation expression/chew",
                    },
                    {
                        "graph_state": "DockPopAngry",
                        "reason": "missing source animation expression/dock_pop_angry",
                    },
                ],
                "export_failures": godot_document.get("failures", []),
            },
        )
    layers = _build_graph_layers(motion_states, expression_states, has_godot_clips)

    graph_path = Path("graphs/main.dorograph.json")
    _write_json(
        output_root / graph_path,
        {
            "$schema": "https://dororo.dev/schemas/dorograph-v1.json",
            "format": GRAPH_FORMAT,
            "version": FORMAT_VERSION,
            "id": "graph.main",
            "layers": layers,
        },
    )
    manifest_path = output_root / "manifest.doroanimpack.json"
    _write_json(
        manifest_path,
        {
            "format": PACK_FORMAT,
            "version": FORMAT_VERSION,
            "model": model_path.stem.removesuffix(".model3"),
            "clips": dict(sorted(clips.items())),
            "graph": graph_path.as_posix(),
        },
    )
    return manifest_path


def _prepare_output_root(output_root: Path) -> None:
    """Remove generated package members so stale source-based paths cannot survive."""
    for directory_name in ("clips", "graphs"):
        directory = output_root / directory_name
        if directory.exists():
            shutil.rmtree(directory)
    for file_name in ("manifest.doroanimpack.json", "migration-report.json"):
        path = output_root / file_name
        if path.exists():
            path.unlink()


def _extract_movement_mouth_clip(run_clip: dict[str, Any]) -> dict[str, Any]:
    mouth_tracks = [
        track for track in run_clip["tracks"] if track["target"]["id"] == "ParamMouthOpenY"
    ]
    if not mouth_tracks:
        raise AnimationFormatError("motion.run: missing ParamMouthOpenY track")
    run_clip["tracks"] = [
        track for track in run_clip["tracks"] if track["target"]["id"] != "ParamMouthOpenY"
    ]
    mouth_value = mouth_tracks[0]["keys"][0]["value"]
    result = {
        "$schema": "https://dororo.dev/schemas/doroanim-v1.json",
        "format": CLIP_FORMAT,
        "version": FORMAT_VERSION,
        "id": "control.movement_mouth_open",
        "duration": 0.0,
        "playback": {"mode": "once", "hold_end": True},
        "fade": {"in": 0.0, "out": 0.0},
        "tracks": [
            {
                "target": {"type": "parameter", "id": "ParamMouthOpenY"},
                "phase": "pre_physics",
                "blend": "override",
                "keys": [
                    {
                        "time": 0.0,
                        "value": mouth_value,
                        "interpolation": {"type": "hold"},
                    }
                ],
            }
        ],
        "events": [],
        "metadata": {
            "source": "godot-animation",
            "source_file": run_clip.get("metadata", {}).get("source_file", ""),
            "role": "high-speed movement",
        },
    }
    parse_clip(run_clip)
    parse_clip(result)
    return result


def _godot_clip_destination(category: str, slug: str) -> tuple[str, Path]:
    if category == "motion" and slug.startswith("head_"):
        direction = slug.removeprefix("head_")
        return (
            f"control.head.{direction}",
            Path("clips") / "control" / "head" / f"{direction}.doroanim.json",
        )
    if category == "motion":
        return (f"motion.{slug}", Path("clips") / "motion" / f"{slug}.doroanim.json")
    if category == "expression" and slug == "dynamic_component":
        return ("control.dynamic", Path("clips") / "control" / "dynamic.doroanim.json")
    if category == "expression" and slug == "eye_blink":
        return ("control.eye_blink", Path("clips") / "control" / "eye_blink.doroanim.json")
    if category == "expression":
        return (
            f"expression.{slug}",
            Path("clips") / "expression" / f"{slug}.doroanim.json",
        )
    raise AnimationFormatError(f"Unsupported Godot animation category {category!r}")


def _convert_godot_animation(
    animation: dict[str, Any],
    clip_id: str,
    category: str,
    slug: str,
) -> dict[str, Any]:
    duration = _number(animation.get("duration"), f"{clip_id}.duration")
    loop_modes = {0: "once", 1: "loop", 2: "ping_pong"}
    loop_mode = animation.get("loop_mode", 0)
    if loop_mode not in loop_modes:
        raise AnimationFormatError(f"{clip_id}.loop_mode: unsupported mode {loop_mode!r}")
    tracks = []
    for index, raw_track in enumerate(_list(animation.get("tracks"), f"{clip_id}.tracks")):
        source = f"{clip_id}.tracks[{index}]"
        track = _mapping(raw_track, source)
        if not track.get("enabled", True):
            continue
        track_type = track.get("type")
        path = _string(track.get("path"), f"{source}.path")
        target_id = path.rsplit(":", 1)[-1]
        if not target_id or target_id == path:
            raise AnimationFormatError(f"{source}.path: cannot resolve parameter ID")
        raw_keys = _list(track.get("keys"), f"{source}.keys")
        if track_type == 6:
            keys = _convert_godot_bezier_keys(raw_keys, source)
        elif track_type == 0:
            keys = _convert_godot_value_keys(
                raw_keys,
                track.get("interpolation", 1),
                source,
            )
        else:
            raise AnimationFormatError(f"{source}.type: unsupported Godot track {track_type!r}")
        blend = "add" if category == "motion" and slug.startswith("head_") else "override"
        tracks.append(
            {
                "target": {"type": "parameter", "id": target_id},
                "phase": "pre_physics",
                "blend": blend,
                "keys": keys,
            }
        )
    if category == "motion" and slug.startswith("head_"):
        existing_targets = {track["target"]["id"] for track in tracks}
        for target_id in ("ParamAngleX", "ParamAngleY", "ParamAngleZ"):
            if target_id not in existing_targets:
                tracks.append(
                    {
                        "target": {"type": "parameter", "id": target_id},
                        "phase": "pre_physics",
                        "blend": "override",
                        "keys": [
                            {
                                "time": 0.0,
                                "value": 0.0,
                                "interpolation": {"type": "hold"},
                            }
                        ],
                    }
                )
    hold_end = loop_modes[loop_mode] == "once" and (
        slug.startswith("head_") or (category == "expression" and slug != "eye_blink")
    )
    result = {
        "$schema": "https://dororo.dev/schemas/doroanim-v1.json",
        "format": CLIP_FORMAT,
        "version": FORMAT_VERSION,
        "id": clip_id,
        "duration": duration,
        "playback": {
            "mode": loop_modes[loop_mode],
            "hold_end": hold_end,
        },
        "fade": {"in": 0.0, "out": 0.0},
        "tracks": tracks,
        "events": [],
        "metadata": {
            "source": "godot-animation",
            "source_file": animation.get("source", ""),
        },
    }
    parse_clip(result)
    return result


def _convert_godot_value_keys(
    raw_keys: list[Any],
    interpolation: Any,
    source: str,
) -> list[dict[str, Any]]:
    if interpolation not in {0, 1}:
        raise AnimationFormatError(
            f"{source}.interpolation: only nearest and linear value tracks are supported"
        )
    interpolation_name = "hold" if interpolation == 0 else "linear"
    keys = []
    for index, raw_key in enumerate(raw_keys):
        key = _mapping(raw_key, f"{source}.keys[{index}]")
        transition = _number(key.get("transition", 1.0), f"{source}.keys[{index}].transition")
        if transition != 1.0:
            raise AnimationFormatError(
                f"{source}.keys[{index}].transition: easing values are not supported"
            )
        keys.append(
            {
                "time": _number(key.get("time"), f"{source}.keys[{index}].time"),
                "value": _number(key.get("value"), f"{source}.keys[{index}].value"),
                "interpolation": {"type": interpolation_name},
            }
        )
    return keys


def _convert_godot_bezier_keys(
    raw_keys: list[Any],
    source: str,
) -> list[dict[str, Any]]:
    keys: list[dict[str, Any]] = []
    decoded = [
        _mapping(raw_key, f"{source}.keys[{index}]") for index, raw_key in enumerate(raw_keys)
    ]
    for index, key in enumerate(decoded):
        time_value = _number(key.get("time"), f"{source}.keys[{index}].time")
        numeric_value = _number(key.get("value"), f"{source}.keys[{index}].value")
        interpolation: dict[str, Any] = {"type": "linear"}
        if index + 1 < len(decoded):
            following = decoded[index + 1]
            following_time = _number(following.get("time"), f"{source}.keys[{index + 1}].time")
            following_value = _number(following.get("value"), f"{source}.keys[{index + 1}].value")
            out_handle = _point_value(key.get("out_handle"), f"{source}.keys[{index}].out_handle")
            in_handle = _point_value(
                following.get("in_handle"),
                f"{source}.keys[{index + 1}].in_handle",
            )
            interpolation = {
                "type": "cubic_bezier",
                "control1": [
                    time_value + out_handle[0],
                    numeric_value + out_handle[1],
                ],
                "control2": [
                    following_time + in_handle[0],
                    following_value + in_handle[1],
                ],
            }
        keys.append(
            {
                "time": time_value,
                "value": numeric_value,
                "interpolation": interpolation,
            }
        )
    return keys


def _build_graph_layers(
    motion_states: dict[str, dict[str, Any]],
    expression_states: dict[str, dict[str, Any]],
    has_godot_clips: bool,
) -> list[dict[str, Any]]:
    if has_godot_clips:
        head_points = _head_blend_points()
        migrated_expression_names = (
            "amaze",
            "bag",
            "doubt",
            "dull",
            "eye_star",
            "silence",
            "smile_eye_closed",
            "sullen",
            "sunglasses",
        )
        expression_states = {"idle": {"clip": "expression.idle"}}
        expression_states.update(
            {name: {"clip": f"expression.{name}"} for name in migrated_expression_names}
        )
        return [
            {
                "id": "locomotion",
                "type": "state_machine",
                "priority": 0,
                "initial": "idle",
                "transition": 0.3,
                "states": {
                    "idle": {"clip": "motion.idle"},
                    "run": {"clip": "motion.run", "speed": 1.5},
                },
            },
            {
                "id": "dynamic",
                "type": "clip",
                "priority": 5,
                "transition": 0.0,
                "blend": "add",
                "clip": "control.dynamic",
            },
            {
                "id": "head",
                "type": "blend_space_2d",
                "priority": 10,
                "transition": 0.0,
                "blend": "override",
                "weight": 0.8,
                "points": head_points,
            },
            {
                "id": "glance",
                "type": "blend_space_2d",
                "priority": 11,
                "transition": 0.0,
                "blend": "override",
                "weight": 1.0,
                "points": head_points,
            },
            {
                "id": "movement_mouth",
                "type": "state_machine",
                "priority": 15,
                "initial": "closed",
                "transition": 0.15,
                "states": {
                    "closed": {"clip": "expression.idle"},
                    "open": {"clip": "control.movement_mouth_open"},
                },
            },
            {
                "id": "movement_eyes",
                "type": "state_machine",
                "priority": 16,
                "initial": "normal",
                "transition": 0.15,
                "blend": "add",
                "states": {
                    "normal": {"clip": "expression.idle"},
                    "stars": {"clip": "expression.eye_star"},
                },
            },
            {
                "id": "expression",
                "type": "state_machine",
                "priority": 20,
                "initial": "idle",
                "transition": 0.15,
                "blend": "add",
                "states": expression_states,
            },
            {
                "id": "eye_blink",
                "type": "one_shot",
                "priority": 30,
                "transition": 0.0,
                "clip": "control.eye_blink",
            },
        ]

    layers: list[dict[str, Any]] = []
    if motion_states:
        initial = "idle" if "idle" in motion_states else next(iter(motion_states))
        layers.append(
            {
                "id": "locomotion",
                "type": "state_machine",
                "priority": 0,
                "initial": initial,
                "transition": 0.3,
                "states": motion_states,
            }
        )
    if expression_states:
        initial = "idle" if "idle" in expression_states else next(iter(expression_states))
        layers.append(
            {
                "id": "expression",
                "type": "state_machine",
                "priority": 20,
                "initial": initial,
                "transition": 0.15,
                "states": expression_states,
            }
        )
    return layers


def _head_blend_points() -> list[dict[str, Any]]:
    return [
        {"position": [-1.0, -1.0], "clip": "control.head.left_down"},
        {"position": [-1.0, 0.0], "clip": "control.head.left"},
        {"position": [-1.0, 1.0], "clip": "control.head.left_up"},
        {"position": [0.0, -1.0], "clip": "control.head.down"},
        {"position": [0.0, 1.0], "clip": "control.head.up"},
        {"position": [1.0, -1.0], "clip": "control.head.right_down"},
        {"position": [1.0, 0.0], "clip": "control.head.right"},
        {"position": [1.0, 1.0], "clip": "control.head.right_up"},
    ]


def _convert_motion_target(curve: dict[str, Any], index: int) -> tuple[str, str]:
    target = curve.get("Target")
    target_id = _string(curve.get("Id"), f"motion3.Curves[{index}].Id")
    if target == "Parameter":
        return ("parameter", target_id)
    if target == "PartOpacity":
        return ("part_opacity", target_id)
    if target == "Model" and target_id in {"EyeBlink", "LipSync"}:
        return ("parameter_group", target_id)
    raise AnimationFormatError(
        f"motion3.Curves[{index}].Target: unsupported target {target!r}/{target_id!r}"
    )


def _convert_segments(raw: list[Any], source: str) -> list[dict[str, Any]]:
    if len(raw) < 2:
        raise AnimationFormatError(f"{source}: expected an initial point")
    keys: list[dict[str, Any]] = [
        {
            "time": _number(raw[0], f"{source}[0]"),
            "value": _number(raw[1], f"{source}[1]"),
            "interpolation": {"type": "linear"},
        }
    ]
    cursor = 2
    while cursor < len(raw):
        segment_type = raw[cursor]
        cursor += 1
        current = keys[-1]
        if segment_type == 0:
            end, cursor = _point(raw, cursor, source)
            current["interpolation"] = {"type": "linear"}
        elif segment_type == 1:
            control1, cursor = _point(raw, cursor, source)
            control2, cursor = _point(raw, cursor, source)
            end, cursor = _point(raw, cursor, source)
            current["interpolation"] = {
                "type": "cubic_bezier",
                "control1": control1,
                "control2": control2,
            }
        elif segment_type == 2:
            end, cursor = _point(raw, cursor, source)
            current["interpolation"] = {"type": "hold"}
        elif segment_type == 3:
            end, cursor = _point(raw, cursor, source)
            current["interpolation"] = {"type": "jump"}
        else:
            raise AnimationFormatError(f"{source}: unsupported segment type {segment_type!r}")
        keys.append(
            {
                "time": end[0],
                "value": end[1],
                "interpolation": {"type": "linear"},
            }
        )
    return keys


def _point(raw: list[Any], cursor: int, source: str) -> tuple[list[float], int]:
    if cursor + 1 >= len(raw):
        raise AnimationFormatError(f"{source}: truncated segment point")
    return (
        [
            _number(raw[cursor], f"{source}[{cursor}]"),
            _number(raw[cursor + 1], f"{source}[{cursor + 1}]"),
        ],
        cursor + 2,
    )


def _point_value(value: Any, source: str) -> tuple[float, float]:
    point = _list(value, source)
    if len(point) != 2:
        raise AnimationFormatError(f"{source}: expected a two-number point")
    return (_number(point[0], f"{source}[0]"), _number(point[1], f"{source}[1]"))


def _metadata(source_format: str, source_file: str | None) -> dict[str, Any]:
    metadata: dict[str, Any] = {"source": source_format}
    if source_file:
        metadata["source_file"] = source_file
    return metadata


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    if not slug:
        raise AnimationFormatError(f"Could not derive an animation ID from {value!r}")
    return slug


def _read_json(path: Path) -> dict[str, Any]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise AnimationFormatError(f"Could not read {path}: {error}") from error
    return _mapping(result, str(path))


def _write_json(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(document, ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )


def _mapping(value: Any, source: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AnimationFormatError(f"{source}: expected an object")
    return value


def _list(value: Any, source: str) -> list[Any]:
    if not isinstance(value, list):
        raise AnimationFormatError(f"{source}: expected an array")
    return value


def _string(value: Any, source: str) -> str:
    if not isinstance(value, str) or not value:
        raise AnimationFormatError(f"{source}: expected a non-empty string")
    return value


def _number(value: Any, source: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AnimationFormatError(f"{source}: expected a number")
    return float(value)


def _optional_number(value: Any, default: float) -> float:
    return default if value is None else _number(value, "optional time")
