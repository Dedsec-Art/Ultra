"""GUI-Vertrag: Ein Schreibfehler darf nicht als Erfolg erscheinen."""

import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ripper_py.gui.main_window import RipperApp
from ripper_py.gui import i18n
from ripper_py.core import thumbs


class _FakeApp:
    def __init__(self):
        self._cfg = {"Theme": "dark", "OutputFolder": "D:/alt"}
        self.logged = []

    def _log(self, message, color=None):
        self.logged.append((message, color))

    def _replace_tmdb_fetcher(self, _api_key):
        pass

    def _apply_appearance(self):
        pass


class TestSettingsSaveFeedback(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("de")

    def test_verifikationsfehler_bleibt_offen_und_unveraendert(self):
        app = _FakeApp()
        with (patch("ripper_py.gui.main_window.save_config", return_value=False),
              patch("ripper_py.gui.main_window.messagebox.showerror") as error):
            result = RipperApp._save_settings_from_panel(
                app, {"Theme": "light", "OutputFolder": "E:/neu"})

        self.assertFalse(result)
        self.assertEqual({"Theme": "dark", "OutputFolder": "D:/alt"}, app._cfg)
        self.assertTrue(any("nicht verifiziert" in msg
                            for msg, _color in app.logged))
        error.assert_called_once()

    def test_werkzeugpfade_werden_in_laufender_engine_aktualisiert(self):
        app = _FakeApp()
        app._engine = SimpleNamespace(
            makemkv="alt-makemkv", mkvmerge="alt-mkvmerge",
            mkvpropedit="alt-mkvpropedit", ffmpeg="", drive_speed="")
        ffmpeg = r"C:\Tools\ffmpeg\bin\ffmpeg.exe"

        with (patch("ripper_py.gui.main_window.save_config", return_value=True),
              patch("ripper_py.gui.main_window.detect_makemkv",
                    return_value="makemkvcon.exe"),
              patch("ripper_py.gui.main_window.detect_mkvmerge",
                    return_value="mkvmerge.exe"),
              patch("ripper_py.gui.main_window.detect_mkvpropedit",
                    return_value="mkvpropedit.exe"),
              patch("ripper_py.gui.main_window.detect_ffprobe",
                    return_value=r"C:\Tools\ffmpeg\bin\ffprobe.exe")):
            result = RipperApp._save_settings_from_panel(
                app, {"FfmpegPath": ffmpeg, "RipSpeed": "0=16"})

        self.assertTrue(result)
        self.assertEqual(ffmpeg, app._ffmpeg)
        self.assertEqual(r"C:\Tools\ffmpeg\bin\ffprobe.exe", app._ffprobe)
        self.assertEqual("makemkvcon.exe", app._engine.makemkv)
        self.assertEqual("mkvmerge.exe", app._engine.mkvmerge)
        self.assertEqual("mkvpropedit.exe", app._engine.mkvpropedit)
        self.assertEqual(ffmpeg, app._engine.ffmpeg)
        self.assertEqual("0=16", app._engine.drive_speed)

    def test_sprache_wird_erst_nach_bestaetigtem_speichern_angewendet(self):
        app = _FakeApp()
        app._cfg["Language"] = "de"
        with (patch(
                "ripper_py.gui.main_window.save_config",
                return_value=False),
              patch("ripper_py.gui.main_window.messagebox.showerror"),
              patch("ripper_py.gui.main_window.I18N.set_language") as setter):
            result = RipperApp._save_settings_from_panel(
                app, {"Language": "en"})
        self.assertFalse(result)
        setter.assert_not_called()
        self.assertEqual(app._cfg["Language"], "de")

    def test_erfolgreiche_speicherung_aktiviert_sprache(self):
        app = _FakeApp()
        app._cfg["Language"] = "de"
        app._engine = SimpleNamespace(
            makemkv="", mkvmerge="", mkvpropedit="", ffmpeg="",
            drive_speed="")
        with (patch(
                "ripper_py.gui.main_window.save_config",
                return_value=True),
              patch("ripper_py.gui.main_window.detect_makemkv", return_value=""),
              patch("ripper_py.gui.main_window.detect_mkvmerge", return_value=""),
              patch(
                  "ripper_py.gui.main_window.detect_mkvpropedit",
                  return_value=""),
              patch("ripper_py.gui.main_window.detect_ffmpeg", return_value=""),
              patch("ripper_py.gui.main_window.detect_ffprobe", return_value=""),
              patch("ripper_py.gui.main_window.I18N.set_language") as setter):
            result = RipperApp._save_settings_from_panel(
                app, {"Language": "en"})
        self.assertTrue(result)
        self.assertEqual(app._cfg["Language"], "en")
        setter.assert_called_once_with("en")

    def test_ungueltige_sprache_wird_nicht_persistiert(self):
        app = _FakeApp()
        app._cfg["Language"] = "en"
        captured = {}

        def _save(candidate):
            captured.update(candidate)
            return False

        with (patch(
                "ripper_py.gui.main_window.save_config",
                side_effect=_save),
              patch("ripper_py.gui.main_window.messagebox.showerror")):
            result = RipperApp._save_settings_from_panel(
                app, {"Language": "klingon"})

        self.assertFalse(result)
        self.assertEqual(captured["Language"], "de")
        self.assertEqual(app._cfg["Language"], "en")

    def test_ffmpeg_vollbuild_neben_projekt_wird_erkannt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_module = root / "ripper_py" / "core" / "thumbs.py"
            fake_module.parent.mkdir(parents=True)
            ffmpeg = (root / "ffmpeg-2026-full_build" / "bin" /
                      "ffmpeg.exe")
            ffmpeg.parent.mkdir(parents=True)
            ffmpeg.write_bytes(b"test")
            with (patch.object(thumbs, "__file__", str(fake_module)),
                  patch.object(thumbs, "which", return_value=None)):
                self.assertEqual(str(ffmpeg.resolve()), thumbs.detect_ffmpeg())


if __name__ == "__main__":
    unittest.main()
