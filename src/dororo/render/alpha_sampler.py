"""Framebuffer alpha sampling for transparent-background input pass-through."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dororo.behavior.constants import InputConstants

try:
    import numpy
    from OpenGL.GL import GL_RGBA, GL_UNSIGNED_BYTE, glReadPixels
except ImportError:
    numpy = None
    GL_RGBA = GL_UNSIGNED_BYTE = glReadPixels = None


@dataclass
class AlphaMap:
    """Physical framebuffer alpha values with logical-coordinate hit testing."""

    values: Any
    pixel_ratio: float
    logical_width: int
    logical_height: int
    threshold: int = InputConstants.ALPHA_OPACITY_THRESHOLD

    def is_opaque(self, x: float, y: float) -> bool:
        """Return whether a logical canvas coordinate is visibly occupied by the model."""
        if not 0 <= x < self.logical_width or not 0 <= y < self.logical_height:
            return False

        pixel_x = min(max(round(x * self.pixel_ratio), 0), self.values.shape[1] - 1)
        pixel_y = min(
            max(round((self.logical_height - y) * self.pixel_ratio), 0),
            self.values.shape[0] - 1,
        )
        return bool(self.values[pixel_y, pixel_x] >= self.threshold)


class AlphaSampler:
    """Read the current OpenGL framebuffer only when input state needs refreshing."""

    def capture(
        self, logical_width: int, logical_height: int, pixel_ratio: float
    ) -> AlphaMap | None:
        """Capture alpha values from the current single-sample OpenGL framebuffer."""
        if numpy is None or glReadPixels is None:
            return None

        pixel_width = round(logical_width * pixel_ratio)
        pixel_height = round(logical_height * pixel_ratio)
        if pixel_width <= 0 or pixel_height <= 0:
            return None

        try:
            pixels = glReadPixels(0, 0, pixel_width, pixel_height, GL_RGBA, GL_UNSIGNED_BYTE)
            rgba = numpy.frombuffer(pixels, dtype=numpy.uint8).reshape(pixel_height, pixel_width, 4)
        except Exception:
            return None

        return AlphaMap(rgba[:, :, 3], pixel_ratio, logical_width, logical_height)
