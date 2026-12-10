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


def find_default_model() -> Path | None:
    """Return the first local Cubism 3 model definition, if one is available."""
    models = sorted(MODEL_ROOT.rglob("*.model3.json"))
    return models[0] if models else None


def animation_directory_for_model(model_path: Path) -> Path:
    """Return the standalone animation directory associated with a model."""
    model_name = model_path.name.removesuffix(".model3.json")
    return ANIMATION_ROOT / model_name
