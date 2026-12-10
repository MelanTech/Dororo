"""QSS loading and dynamic-property refresh helpers."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files

from PySide6.QtWidgets import QWidget


@lru_cache(maxsize=None)
def load_stylesheet(name: str) -> str:
    """Load one packaged QSS file."""
    return files("dororo.ui.styles").joinpath(name).read_text(encoding="utf-8")


def set_style_property(widget: QWidget, name: str, value: object) -> None:
    """Set a dynamic Qt property and immediately refresh matching selectors."""
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
