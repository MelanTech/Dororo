"""Qt OpenGL adapter for the composed desktop-pet runtime."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QMouseEvent, QSurfaceFormat, QWheelEvent
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from dororo.render.constants import DisplayConstants
from dororo.render.model_paths import find_default_model
from dororo.runtime.pet_runtime import PetRuntime


class PetCanvas(QOpenGLWidget):
    """Own Qt OpenGL lifecycle and forward UI events to ``PetRuntime``."""

    initialization_failed = Signal(str)
    startup_skin_failed = Signal(str, bool)
    model_loaded = Signal(str)
    docking_changed = Signal(bool)
    toolbar_toggle_requested = Signal()

    def __init__(self, runtime: PetRuntime, parent: Any = None) -> None:
        super().__init__(parent)
        self._runtime = runtime
        self._docked: bool | None = None
        self._fps_limit = DisplayConstants.DEFAULT_FPS
        self._vsync_enabled = False

        surface_format = QSurfaceFormat()
        surface_format.setAlphaBufferSize(DisplayConstants.ALPHA_BUFFER_SIZE)
        # Alpha readback drives transparent-background input pass-through.
        surface_format.setSamples(0)
        surface_format.setSwapInterval(0)
        self.setFormat(surface_format)
        self.setAutoFillBackground(False)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._frame_timer = QTimer(self)
        self._frame_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._frame_timer.timeout.connect(self.update)

    def initializeGL(self) -> None:
        """Create the model after Qt has made this OpenGL context current."""
        try:
            self._runtime.initialize_context(self.width(), self.height(), self.devicePixelRatioF())
        except Exception as error:
            fallback = find_default_model(exclude=self._runtime.model_path)
            if fallback is None:
                self.initialization_failed.emit(str(error))
                self.startup_skin_failed.emit(str(error), False)
                return
            try:
                self._runtime.load_skin(
                    fallback, self.width(), self.height(), self.devicePixelRatioF()
                )
            except Exception as fallback_error:
                self.initialization_failed.emit(str(fallback_error))
                self.startup_skin_failed.emit(f"{error}\n{fallback_error}", False)
                return
            self.startup_skin_failed.emit(str(error), True)

        self._restart_frame_timer()
        model_path = self._runtime.model_path
        self.model_loaded.emit(str(model_path) if model_path is not None else "")

    def apply_skin(self, path: Path, persist: Callable[[], None]) -> None:
        if not self.isValid():
            raise RuntimeError("OpenGL context is unavailable")
        self.makeCurrent()
        try:
            self._runtime.load_skin(
                path, self.width(), self.height(), self.devicePixelRatioF(), persist
            )
        finally:
            self.doneCurrent()
        self._restart_frame_timer()
        self.update()
        self.model_loaded.emit(str(path))

    def set_fps_limit(self, fps: int) -> None:
        """Apply a custom frame timer when VSync is disabled."""
        self._fps_limit = max(DisplayConstants.MIN_FPS, min(DisplayConstants.MAX_FPS, int(fps)))
        self._restart_frame_timer()

    def set_vsync_enabled(self, enabled: bool) -> None:
        """Switch between display-paced rendering and custom FPS timing."""
        self._vsync_enabled = bool(enabled)
        surface_format = self.format()
        surface_format.setSwapInterval(1 if self._vsync_enabled else 0)
        self.setFormat(surface_format)
        self._restart_frame_timer()

    def paintGL(self) -> None:
        """Advance and render the local pet runtime."""
        if not self._runtime.is_model_loaded:
            return
        local_cursor = self.mapFromGlobal(QCursor.pos())
        self._runtime.render_frame(
            local_cursor, self.width(), self.height(), self.devicePixelRatioF()
        )
        self._emit_docking_change()

    def resizeGL(self, width: int, height: int) -> None:
        """Forward physical-size-aware resize events to the runtime."""
        self._runtime.resize(width, height, self.devicePixelRatioF())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Forward left-button press to the independent window-drag behavior."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._runtime.begin_window_drag(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.MiddleButton:
            if not self._runtime.is_docked:
                self.toolbar_toggle_requested.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Forward movement to the independent window-drag behavior."""
        self._runtime.update_window_drag(event.globalPosition().toPoint())
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Forward left-button release to the independent window-drag behavior."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._runtime.end_window_drag()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Forward wheel steps to the independent window-scale behavior."""
        self._runtime.scale_window(event.angleDelta().y() / DisplayConstants.WHEEL_DEGREES_PER_STEP)
        event.accept()

    def _emit_docking_change(self) -> None:
        """Notify the window layer only when the shared dock state changes."""
        docked = self._runtime.is_docked
        if docked == self._docked:
            return
        self._docked = docked
        self.docking_changed.emit(docked)

    def _restart_frame_timer(self) -> None:
        if self._vsync_enabled:
            interval_ms = DisplayConstants.VSYNC_FRAME_INTERVAL_MS
        else:
            interval_ms = max(
                1,
                round(DisplayConstants.MILLISECONDS_PER_SECOND / self._fps_limit),
            )
        if self._frame_timer.isActive():
            self._frame_timer.stop()
        self._frame_timer.start(interval_ms)
