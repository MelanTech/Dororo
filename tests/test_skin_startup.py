"""Regression coverage for visible startup skin warnings."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from dororo.i18n import t
from dororo.render.model_paths import startup_model
from dororo.ui.main_window import MainWindow
from dororo.ui.pet_canvas import PetCanvas


class SkinStartupTests(unittest.TestCase):
    def test_missing_saved_skin_warns_even_when_starting_in_island(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            default = root / "Doro.model3.json"
            default.touch()
            with patch("dororo.render.model_paths.MODEL_ROOT", root):
                self.assertEqual(startup_model(""), (default, False))
                self.assertEqual(startup_model(default.name), (default, False))
                path, missing = startup_model("missing.model3.json")
        self.assertEqual(path, default)
        window = Mock(_startup_skin_missing=missing)
        window._settings.settings.window.island_enabled = True
        MainWindow.show_initial_surface(window)
        MainWindow.show_initial_surface(window)
        window._island.show.assert_called()
        window._set_pet_visible.assert_not_called()
        window._show_startup_skin_warning.assert_called_once_with(t("app.skin_missing"))

    def test_invalid_saved_skin_warns_after_default_loads(self):
        selected, default = Path("invalid.model3.json"), Path("Doro.model3.json")
        canvas = Mock()
        canvas._runtime.model_path = selected
        canvas._runtime.initialize_context.side_effect = ValueError("invalid model")

        def load_fallback(path, *_):
            canvas._runtime.model_path = path

        canvas._runtime.load_skin.side_effect = load_fallback
        with patch("dororo.ui.pet_canvas.find_default_model", return_value=default):
            PetCanvas.initializeGL(canvas)
        canvas.model_loaded.emit.assert_called_once_with(str(default))
        canvas.initialization_failed.emit.assert_not_called()
        canvas.startup_skin_failed.emit.assert_called_once_with("invalid model", True)

        window = Mock()
        window._settings.settings.skin_id = selected.name
        with patch("dororo.ui.main_window.QTimer") as timer:
            MainWindow._on_startup_skin_failed(window, "invalid model", True)
            timer.singleShot.call_args.args[-1]()
        window._show_startup_skin_warning.assert_called_once_with(
            t("app.skin_fallback"), "invalid model"
        )
