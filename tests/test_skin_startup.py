"""Regression coverage for visible startup skin warnings."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from dororo.i18n import t
from dororo.render.model_paths import fallback_models, startup_model
from dororo.ui.main_window import MainWindow
from dororo.ui.pet_canvas import PetCanvas


class SkinStartupTests(unittest.TestCase):
    def test_missing_saved_skin_warns_once_at_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            default = root / "Doro.model3.json"
            default.touch()
            other = root / "A.model3.json"
            other.touch()
            with patch("dororo.render.model_paths.MODEL_ROOT", root):
                self.assertEqual(fallback_models(), [default, other])
                self.assertEqual(startup_model(""), (default, False))
                self.assertEqual(startup_model(default.name), (default, False))
                path, missing = startup_model("missing.model3.json")
        self.assertEqual(path, default)
        window = Mock(_startup_skin_missing=missing)
        MainWindow.show_initial_surface(window)
        MainWindow.show_initial_surface(window)
        window.show.assert_called()
        window._show_startup_skin_warning.assert_called_once_with(t("app.skin_missing"))

    def test_invalid_saved_skin_warns_after_default_loads(self):
        selected, default = Path("invalid.model3.json"), Path("Doro.model3.json")
        canvas = Mock()
        canvas._runtime.model_path = selected
        canvas._runtime.initialize_context.side_effect = ValueError("invalid model")

        def load_fallback(path, *_):
            canvas._runtime.model_path = path

        canvas._runtime.load_skin.side_effect = load_fallback
        with patch("dororo.ui.pet_canvas.fallback_models", return_value=[default]):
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

    def test_startup_tries_later_skin_when_doro_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            selected = root / "Konata.model3.json"
            broken = root / "Broken.model3.json"
            ryo = root / "Ryo.model3.json"
            later = root / "Z.model3.json"
            for path in (later, ryo, selected, broken):
                path.touch()

            canvas = Mock()
            canvas.width.return_value = 320
            canvas.height.return_value = 240
            canvas.devicePixelRatioF.return_value = 2.0
            canvas._runtime.initialize_context.side_effect = ValueError("invalid Konata")

            def load_fallback(path, *_):
                if path == broken:
                    raise ValueError("invalid Broken")
                canvas._runtime.model_path = path

            canvas._runtime.load_skin.side_effect = load_fallback
            with patch("dororo.render.model_paths.MODEL_ROOT", root):
                self.assertEqual(startup_model(selected.name), (selected, False))
                canvas._runtime.model_path = selected
                PetCanvas.initializeGL(canvas)

            canvas._runtime.initialize_context.assert_called_once_with(320, 240, 2.0)
            self.assertEqual(
                canvas._runtime.load_skin.call_args_list,
                [call(broken, 320, 240, 2.0), call(ryo, 320, 240, 2.0)],
            )
            canvas.model_loaded.emit.assert_called_once_with(str(ryo))
            canvas.initialization_failed.emit.assert_not_called()
            canvas.startup_skin_failed.emit.assert_called_once_with(
                "invalid Konata\ninvalid Broken", True
            )
