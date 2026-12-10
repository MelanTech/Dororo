"""Application entry point."""

from dororo.app import run


def main() -> int:
    """Start the desktop application."""
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
