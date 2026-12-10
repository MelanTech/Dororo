"""Run Dororo from a source checkout."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def main() -> int:
    """Import the source-tree entry point after extending ``sys.path``."""
    from dororo.__main__ import main as run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
