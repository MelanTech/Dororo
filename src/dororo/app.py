"""Application composition root."""

import sys

from PySide6.QtWidgets import QApplication

from dororo.platform.tray_icon import create_application_icon
from dororo.render.model_controller import dispose_live2d_runtime, initialize_live2d_runtime
from dororo.settings.controller import SettingsController
from dororo.ui.main_window import MainWindow


def run() -> int:
    """Create the application and enter Qt's event loop."""
    app = QApplication(sys.argv)
    app.setWindowIcon(create_application_icon())

    runtime_initialized = False
    try:
        runtime_initialized = initialize_live2d_runtime()
    except Exception:
        # The canvas surfaces runtime initialization errors without preventing Qt from starting.
        runtime_initialized = False

    settings = SettingsController()
    if sys.platform == "darwin":
        settings.set_show_dock_icon(settings.settings.window.show_dock_icon)
    window = MainWindow(settings)
    window.show_initial_surface()

    try:
        return app.exec()
    finally:
        if runtime_initialized:
            dispose_live2d_runtime()
