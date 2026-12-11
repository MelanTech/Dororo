"""Qt OpenGL adapter for the composed desktop-pet runtime."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QHideEvent, QMouseEvent, QSurfaceFormat, QWheelEvent
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from dororo.platform.input_transparency import is_right_mouse_button_down
from dororo.render.constants import DisplayConstants
from dororo.runtime.pet_runtime import PetRuntime


class PetCanvas(QOpenGLWidget):
    """Own Qt OpenGL lifecycle and forward UI events to ``PetRuntime``."""

    initialization_failed = Signal(str)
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
            self.initialization_failed.emit(str(error))
            return

        self._restart_frame_timer()
        model_path = self._runtime.model_path
        self.model_loaded.emit(str(model_path) if model_path is not None else "")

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
        # Trust Qt button events while the canvas can receive them.
        if (
            self._runtime.is_petting_held
            and (self._runtime.state.input_is_transparent or not self.rect().contains(local_cursor))
            and not is_right_mouse_button_down()
        ):
            self._runtime.end_petting()
        self._runtime.render_frame(
            local_cursor, self.width(), self.height(), self.devicePixelRatioF()
        )
        self._emit_docking_change()

    def resizeGL(self, width: int, height: int) -> None:
        """Forward physical-size-aware resize events to the runtime."""
        self._runtime.resize(width, height, self.devicePixelRatioF())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Dispatch model interaction and window controls by mouse button."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._runtime.begin_window_drag(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.MiddleButton:
            if not self._runtime.is_docked:
                self.toolbar_toggle_requested.emit()
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton and self._runtime.begin_petting(
            event.position().toPoint(), self.devicePixelRatioF()
        ):
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Forward movement to the independent window-drag behavior."""
        self._runtime.update_window_drag(event.globalPosition().toPoint())
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """End the gesture associated with the released button."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._runtime.end_window_drag()
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton and self._runtime.is_petting_held:
            self._runtime.end_petting()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        """Cancel petting when the canvas stops receiving input."""
        self._runtime.end_petting()
        super().hideEvent(event)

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
