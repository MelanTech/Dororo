"""Hatch build customization for bundled native platform libraries."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    """Mark wheels containing the macOS helper library as platform-specific."""

    def initialize(self, version: str, build_data: dict[str, object]) -> None:
        del version
        native_library = Path("src/dororo/platform/native/libdororo_window_constraints.dylib")
        if self.target_name != "wheel" or not native_library.is_file():
            return
        if sys.platform != "darwin":
            return
        if platform.machine() != "arm64":
            msg = "The bundled window helper currently supports macOS arm64 only"
            raise RuntimeError(msg)
        build_data["force_include"][str(native_library)] = (
            "dororo/platform/native/libdororo_window_constraints.dylib"
        )
        build_data["pure_python"] = False
        build_data["tag"] = "py3-none-macosx_11_0_arm64"
