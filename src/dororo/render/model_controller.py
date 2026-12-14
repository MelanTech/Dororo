"""Live2D runtime ownership and model rendering operations."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from dororo.animation.types import ParameterMetadata

try:
    import live2d.v3 as live2d
except ImportError as error:
    live2d = None
    LIVE2D_IMPORT_ERROR = error
else:
    LIVE2D_IMPORT_ERROR = None


def initialize_live2d_runtime() -> bool:
    """Initialize the process-wide Live2D runtime before a Qt OpenGL context is shown."""
    if live2d is None:
        return False
    live2d.init()
    return True


def dispose_live2d_runtime() -> None:
    """Release the process-wide Live2D runtime."""
    if live2d is not None:
        live2d.dispose()


class ModelController:
    """Own one Cubism model and expose framework-independent render operations."""

    def __init__(self, model_path: Path | None) -> None:
        self.model_path = model_path
        self._model: Any = None
        self._part_indices: dict[str, int] = {}
        self._drawable_indices: dict[str, int] = {}
        self._drawable_hit_test: Callable[[int, float, float], bool] | None = None
        self._parameter_metadata: dict[str, ParameterMetadata] = {}
        self._parameter_groups: dict[str, tuple[str, ...]] = {}
        self._horizontal_flipped = False
        self._scale_x = 1.0

    @property
    def is_loaded(self) -> bool:
        """Whether a model is ready to update and draw."""
        return self._model is not None

    def initialize_context(self, width: int, height: int) -> None:
        """Bind live2d-py to the current OpenGL context and load the configured model."""
        if live2d is None:
            raise RuntimeError("未安装 live2d-py。请先安装支持当前平台的运行时。")
        if self.model_path is None:
            raise RuntimeError("未找到模型。请将 *.model3.json 放入 resources/models/。")

        self._validate_model_files()

        gl_initializer = getattr(live2d, "glInit", None) or getattr(live2d, "glewInit", None)
        if gl_initializer is None:
            raise RuntimeError("当前 live2d-py 运行时不提供 OpenGL 初始化接口。")

        gl_initializer()
        self._model = live2d.LAppModel()
        self._model.LoadModelJson(str(self.model_path))
        if not self._model.GetParamIds():
            raise ValueError("Cubism did not load any model parameters")
        self._part_indices = {
            part_id: index for index, part_id in enumerate(self._model.GetPartIds())
        }
        get_drawable_ids = getattr(self._model, "GetDrawableIds", None)
        self._drawable_indices = (
            {drawable_id: index for index, drawable_id in enumerate(get_drawable_ids())}
            if get_drawable_ids is not None
            else {}
        )
        self._drawable_hit_test = getattr(self._model, "IsDrawableHit", None)
        if self._drawable_hit_test is None:
            # Some live2d-py builds expose mesh hits only on the wrapped native Model.
            native_model = getattr(self._model, "_model", None)
            self._drawable_hit_test = getattr(native_model, "IsDrawableHit", None)
        self._parameter_metadata = {}
        for index, parameter_id in enumerate(self._model.GetParamIds()):
            parameter = self._model.GetParameter(index)
            self._parameter_metadata[parameter_id] = ParameterMetadata(
                minimum=float(parameter.min),
                maximum=float(parameter.max),
                default=float(parameter.default),
            )
        self._parameter_groups = self._load_parameter_groups()
        self.resize(width, height)
        self._apply_scale_x()

    def _validate_model_files(self) -> None:
        """Reject incomplete exports before calling the native loader."""
        path = self.model_path
        if path is None:
            raise ValueError("No model selected")
        document = json.loads(path.read_text(encoding="utf-8-sig"))
        if document.get("Version") != 3:
            raise ValueError("Expected a Cubism 3 model definition")
        references = document["FileReferences"]
        textures = references["Textures"]
        if not isinstance(textures, list) or not textures:
            raise ValueError("Missing model textures")
        files = [references["Moc"], *textures]
        files.extend(
            references[key] for key in ("Physics", "Pose", "UserData") if key in references
        )
        files.extend(entry["File"] for entry in references.get("Expressions", []))
        for motions in references.get("Motions", {}).values():
            files.extend(entry["File"] for entry in motions)
        for filename in files:
            reference = path.parent / filename
            if not filename or not reference.is_file() or reference.stat().st_size == 0:
                raise ValueError(f"Missing or empty model file: {filename}")
        with (path.parent / references["Moc"]).open("rb") as moc:
            if moc.read(4) != b"MOC3":
                raise ValueError("Invalid Cubism model data")

    def release(self) -> None:
        """Free native model resources while its OpenGL context is current."""
        self._model = None

    def resize(self, width: int, height: int) -> None:
        """Match the model coordinate system to the physical framebuffer dimensions."""
        if self._model is not None:
            self._model.Resize(width, height)

    def update(self) -> None:
        """Advance model animation, physics, and built-in drag interpolation."""
        if self._model is not None:
            self._model.Update()

    def draw(self) -> None:
        """Draw the model into the current OpenGL framebuffer."""
        if self._model is not None:
            self._model.Draw()

    def set_drag_target(self, x: float, y: float) -> None:
        """Set a physical-pixel gaze target for the built-in Cubism drag manager."""
        if self._model is not None:
            self._model.Drag(x, y)

    def is_drawable_hit(self, drawable_id: str, x: float, y: float) -> bool:
        """Hit-test the drawable mesh in physical framebuffer coordinates."""
        index = self._drawable_indices.get(drawable_id)
        if self._drawable_hit_test is None or index is None:
            return False
        return bool(self._drawable_hit_test(index, x, y))

    def set_offset(self, x: float, y: float) -> None:
        """Move the model in normalized scene coordinates."""
        if self._model is not None:
            self._model.SetOffset(x, y)

    def set_rotation(self, degrees: float) -> None:
        """Set the model rotation in degrees around its scene center."""
        if self._model is not None:
            self._model.Rotate(degrees)

    @property
    def is_horizontal_flipped(self) -> bool:
        """Whether the model is mirrored around its vertical axis."""
        return self._horizontal_flipped

    def set_horizontal_flip(self, flipped: bool) -> None:
        """Mirror the rendered model without changing its window geometry."""
        flipped = bool(flipped)
        if flipped == self._horizontal_flipped:
            return
        self._horizontal_flipped = flipped
        self._apply_scale_x()

    def set_part_opacity(self, part_id: str, opacity: float) -> None:
        """Set a named model part's visibility when the model provides that part."""
        if self._model is None:
            return
        index = self._part_indices.get(part_id)
        if index is not None:
            self._model.SetPartOpacity(index, opacity)

    def parameter_ids(self) -> frozenset[str]:
        """Return parameter IDs exposed by the loaded model."""
        return frozenset(self._parameter_metadata)

    def parameter_metadata(self) -> dict[str, ParameterMetadata]:
        """Return a copy of the loaded model's parameter limits and defaults."""
        return dict(self._parameter_metadata)

    def parameter_groups(self) -> dict[str, tuple[str, ...]]:
        """Return named parameter groups declared in the model3 document."""
        return dict(self._parameter_groups)

    def part_ids(self) -> frozenset[str]:
        """Return model part IDs available for opacity animation."""
        return frozenset(self._part_indices)

    def get_parameter(self, parameter_id: str) -> float | None:
        """Read one parameter value by stable ID."""
        if self._model is None:
            return None
        try:
            index = list(self._model.GetParamIds()).index(parameter_id)
        except ValueError:
            return None
        return float(self._model.GetParameterValue(index))

    def set_parameter(self, parameter_id: str, value: float) -> bool:
        """Set and persist one parameter for the next Cubism update."""
        if self._model is None or parameter_id not in self._parameter_metadata:
            return False
        self._model.SetParameterValue(parameter_id, float(value))
        return True

    def set_parameters(self, values: dict[str, float]) -> None:
        """Set a group of parameters, ignoring targets absent from the model."""
        for parameter_id, value in values.items():
            self.set_parameter(parameter_id, value)

    def apply_model_transforms(self, values: dict[str, float]) -> None:
        """Apply supported model-local transforms from an animation frame."""
        if self._model is None:
            return
        setter_names = {
            "offset_x": "SetOffsetX",
            "offset_y": "SetOffsetY",
            "rotation": "Rotate",
            "scale_y": "SetScaleY",
        }
        for transform_id, value in values.items():
            if transform_id == "scale_x":
                self._scale_x = value
                self._apply_scale_x()
                continue
            setter_name = setter_names.get(transform_id)
            if setter_name is not None:
                getattr(self._model, setter_name)(value)

    def reset_expressions(self) -> None:
        """Clear Cubism's built-in expression manager."""
        if self._model is not None:
            self._model.ResetExpressions()

    def prepare_custom_animation(
        self,
        *,
        auto_blink: bool = True,
        auto_breath: bool = True,
    ) -> None:
        """Disable conflicting motion/expression playback while retaining Cubism physics."""
        if self._model is None:
            return
        self._model.StopAllMotions()
        self._model.ResetExpressions()
        self._model.SetAutoBlinkEnable(auto_blink)
        self._model.SetAutoBreathEnable(auto_breath)

    def expression_ids(self) -> frozenset[str]:
        """Return expression IDs declared by the loaded model."""
        if self._model is None:
            return frozenset()
        return frozenset(self._model.GetExpressionIds())

    def set_expression(self, expression_id: str) -> bool:
        """Apply a declared expression and report whether the request was accepted."""
        if self._model is None or expression_id not in self.expression_ids():
            return False
        self._model.SetExpression(expression_id)
        return True

    def start_motion(self, group: str, index: int, priority: int = 3) -> bool:
        """Start a declared motion group entry when the model provides it."""
        if self._model is None:
            return False
        motions = self._model.GetMotions()
        if group not in motions or not 0 <= index < len(motions[group]):
            return False
        self._model.StartMotion(group, index, priority)
        return True

    def stop_all_motions(self) -> None:
        """Stop active model motions."""
        if self._model is not None:
            self._model.StopAllMotions()

    def _apply_scale_x(self) -> None:
        if self._model is None:
            return
        direction = -1.0 if self._horizontal_flipped else 1.0
        self._model.SetScaleX(abs(self._scale_x) * direction)

    def _load_parameter_groups(self) -> dict[str, tuple[str, ...]]:
        if self.model_path is None:
            return {}
        try:
            document = json.loads(self.model_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        groups: dict[str, tuple[str, ...]] = {}
        for raw_group in document.get("Groups", []):
            if not isinstance(raw_group, dict) or raw_group.get("Target") != "Parameter":
                continue
            name = raw_group.get("Name")
            ids = raw_group.get("Ids")
            if isinstance(name, str) and isinstance(ids, list):
                groups[name] = tuple(item for item in ids if isinstance(item, str))
        return groups

    @staticmethod
    def clear_framebuffer() -> None:
        """Clear the current framebuffer with a transparent background."""
        if live2d is not None:
            live2d.clearBuffer()
