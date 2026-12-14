"""Qt OpenGL adapter for the composed desktop-pet runtime."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import (
    QCursor,
    QFocusEvent,
    QHideEvent,
    QKeyEvent,
    QMouseEvent,
    QSurfaceFormat,
    QWheelEvent,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QApplication

from dororo.platform.input_transparency import is_right_mouse_button_down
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
    window_drag_released = Signal(QPoint)

    def __init__(self, runtime: PetRuntime, parent: Any = None) -> None:
        super().__init__(parent)
        self._runtime = runtime
        self._docked: bool | None = None
        self._fps_limit = DisplayConstants.DEFAULT_FPS
        self._vsync_enabled = False
        self._drag_origin: QPoint | None = None
        self._drag_moved = False
        self._awaiting_drag_release = False
        self._awaiting_drag_reentry = False

        surface_format = QSurfaceFormat()
        surface_format.setAlphaBufferSize(DisplayConstants.ALPHA_BUFFER_SIZE)
        # Alpha readback drives transparent-background input pass-through.
        surface_format.setSamples(0)
        surface_format.setSwapInterval(0)
        self.setFormat(surface_format)
        self.setAutoFillBackground(False)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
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
        # Trust Qt button events while the canvas can receive them.
        if (
            self._runtime.is_petting_held
            and (self._runtime.state.input_is_transparent or not self.rect().contains(local_cursor))
            and not is_right_mouse_button_down()
        ):
            self._runtime.end_petting()
        if self.rect().contains(local_cursor):
            self._awaiting_drag_reentry = False
        self._runtime.render_frame(
            local_cursor,
            self.width(),
            self.height(),
            self.devicePixelRatioF(),
            keep_mouse_input=self._awaiting_drag_release or self._awaiting_drag_reentry,
        )
        self._emit_docking_change()

    def resizeGL(self, width: int, height: int) -> None:
        """Forward physical-size-aware resize events to the runtime."""
        self._runtime.resize(width, height, self.devicePixelRatioF())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Dispatch model interaction and window controls by mouse button."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._awaiting_drag_release = False
            self._awaiting_drag_reentry = False
            position = event.globalPosition().toPoint()
            self._runtime.begin_window_drag(position)
            if self._runtime.window_drag.is_dragging:
                self._drag_origin = position
                self._drag_moved = False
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
        position = event.globalPosition().toPoint()
        if (
            self._drag_origin is not None
            and (position - self._drag_origin).manhattanLength() >= QApplication.startDragDistance()
        ):
            self._drag_moved = True
        self._runtime.update_window_drag(position)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """End the gesture associated with the released button."""
        if event.button() == Qt.MouseButton.LeftButton:
            released_drag = self._drag_moved and self._runtime.window_drag.is_dragging
            # A release outside the canvas can leave native input enabled safely.
            # Keep it ready for a press on the model before the next rendered frame.
            self._awaiting_drag_reentry = self._awaiting_drag_release and not self.rect().contains(
                event.position().toPoint()
            )
            self._finish_window_drag()
            if released_drag:
                self.window_drag_released.emit(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton and self._runtime.is_petting_held:
            self._runtime.end_petting()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self._drag_origin is not None:
            self._finish_window_drag()
            self._awaiting_drag_release = True
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        self._awaiting_drag_release = False
        if self._drag_origin is not None:
            self._finish_window_drag()
        super().focusOutEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self._runtime.end_petting()
        self.cancel_window_drag()
        super().hideEvent(event)

    def cancel_window_drag(self) -> None:
        self._awaiting_drag_release = False
        self._awaiting_drag_reentry = False
        if self._drag_origin is not None:
            self._finish_window_drag()
        if self.mouseGrabber() is self:
            self.releaseMouse()

    def _finish_window_drag(self) -> None:
        self._awaiting_drag_release = False
        self._drag_origin = None
        self._drag_moved = False
        self._runtime.end_window_drag()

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
