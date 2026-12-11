"""Move explicitly dropped local entries through the system Trash API."""

from __future__ import annotations

import stat
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QFile, QMimeData

from dororo.i18n import t


def dropped_file_paths(mime_data: QMimeData) -> tuple[Path, ...]:
    """Read local paths, rejecting mixed local and remote URL drags."""
    paths: dict[Path, None] = {}
    for url in mime_data.urls():
        local_path = url.toLocalFile()
        if not url.isLocalFile() or url.host() or "\0" in local_path:
            return ()
        path = Path(local_path)
        if not path.is_absolute() or path.anchor.startswith(("//", "\\\\")) or ".." in path.parts:
            return ()
        paths[path] = None
    return tuple(paths)


def trash_dropped_paths(
    paths: tuple[Path, ...], *, can_trash: Callable[[], bool]
) -> tuple[int, dict[Path, str]]:
    """Move each selected item once, with selected directories covering their descendants."""
    moved = 0
    failures: dict[Path, str] = {}
    directories: set[Path] = set()
    for path in sorted(paths, key=lambda item: len(item.parts)):
        if any(parent in directories for parent in path.parents):
            continue
        try:
            mode = _unlinked_item_mode(path)
        except OSError as error:
            failures[path] = error.strerror or str(error)
            continue
        if mode is None or not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            failures[path] = t("feed.unsupported_item")
            continue
        if stat.S_ISDIR(mode):
            directories.add(path)
        item = QFile(str(path))
        if not can_trash():
            break
        if item.moveToTrash():
            moved += 1
        else:
            failures[path] = item.errorString()
    return moved, failures


def _unlinked_item_mode(path: Path) -> int | None:
    """Check the path from root to leaf without opening or enumerating its contents."""
    if not path.parents:
        return None
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            return None
    return info.st_mode
