"""Stable access to resources shipped inside the Dororo package."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path


def resource_path(*parts: str) -> Path:
    """Return an installed-package path for a bundled resource."""
    resource = files("dororo.resources").joinpath(*parts)
    return Path(str(resource))


def icon_path(name: str) -> Path:
    """Return the path of a bundled application icon."""
    return resource_path("icons", name)
