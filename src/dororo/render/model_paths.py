"""Local Live2D model discovery."""

from __future__ import annotations

import sys
from pathlib import Path


def _bundle_root() -> Path:
    """Return the directory that contains the bundled ``resources`` tree."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root is not None:
        return Path(frozen_root)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent / "Resources"
    return Path(__file__).resolve().parents[3]


def resource_root() -> Path:
    """Return the base directory holding local model and animation assets."""
    return _bundle_root() / "resources"


MODEL_ROOT = resource_root() / "models"
ANIMATION_ROOT = resource_root() / "animations"


def discover_models() -> list[Path]:
    return sorted(path for path in MODEL_ROOT.rglob("*.model3.json") if path.is_file())


def model_id(path: Path) -> str:
    return path.relative_to(MODEL_ROOT).as_posix()


def find_default_model(*, exclude: Path | None = None) -> Path | None:
    """Prefer the original Doro model, then use discovery order."""
    models = [path for path in discover_models() if path != exclude]
    return next(
        (path for path in models if path.name == "Doro.model3.json"),
        models[0] if models else None,
    )


def animation_directory_for_model(model_path: Path) -> Path:
    """Return the standalone animation directory associated with a model."""
    model_name = model_path.name.removesuffix(".model3.json")
    return ANIMATION_ROOT / model_name


def startup_model(skin_id: str) -> tuple[Path | None, bool]:
    """Resolve the saved model and report whether its definition is missing."""
    if skin_id:
        for path in discover_models():
            if model_id(path) == skin_id:
                return path, False
    return find_default_model(), bool(skin_id)
