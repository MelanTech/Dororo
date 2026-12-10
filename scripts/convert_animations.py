"""Convert a model's Cubism animations into the Dororo runtime format."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dororo.animation.converters import convert_model_animations  # noqa: E402
from dororo.render.model_paths import animation_directory_for_model  # noqa: E402


def main() -> int:
    """Run the animation pack converter."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Path to a Cubism *.model3.json file")
    parser.add_argument(
        "--output",
        type=Path,
        help="Output directory; defaults to resources/animations/<model-name>",
    )
    parser.add_argument(
        "--godot-export",
        type=Path,
        help="Optional JSON produced by scripts/godot/export_animations.gd",
    )
    arguments = parser.parse_args()
    model_path = arguments.model.resolve()
    output = (
        arguments.output.resolve()
        if arguments.output is not None
        else animation_directory_for_model(model_path)
    )
    manifest = convert_model_animations(
        model_path,
        output,
        godot_export_path=(
            arguments.godot_export.resolve() if arguments.godot_export is not None else None
        ),
    )
    print(manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
