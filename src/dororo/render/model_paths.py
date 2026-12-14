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


def fallback_models(*, exclude: Path | None = None) -> list[Path]:
    """List Doro models first, preserving discovery order within each group."""
    models = [path for path in discover_models() if path != exclude]
    return sorted(models, key=lambda path: path.name != "Doro.model3.json")


def find_default_model() -> Path | None:
    """Return the first startup fallback, if one is installed."""
    return next(iter(fallback_models()), None)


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
