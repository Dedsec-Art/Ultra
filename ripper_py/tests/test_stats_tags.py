# tests/test_stats_tags.py – Statistik-Tag-Phase: Wachen, Engine-Schalter,
# dynamisches Zeitbudget (der fixe 120-s-Timeout riss grosse Dateien still ab).
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ripper_py.core.metadata import add_stats_tags
from ripper_py.core.engine import RipEngine


class TestAddStatsTags(unittest.TestCase):
    def test_wache_datei_fehlt(self):
        ok, err = add_stats_tags(Path("/gibt/es/nicht.mkv"), "/auch/nicht")
        self.assertFalse(ok)
        self.assertIn("Datei", err)

    def test_wache_tool_fehlt(self):
        f = Path(tempfile.mkdtemp()) / "x.mkv"
        f.write_bytes(b"\x1a\x45\xdf\xa3")
        ok, err = add_stats_tags(f, "/kein/mkvpropedit")
        self.assertFalse(ok)
        self.assertIn("mkvpropedit", err)

    @unittest.skipUnless(sys.platform.startswith("win"),
                         "creationflags/Fake-.bat nur unter Windows")
    def test_erfolg_mit_fake_tool(self):
        # Fake-mkvpropedit (.bat, exit 0): Budget-Zweig laeuft durch,
        # Rueckgabe (True, "") – der dynamische Timeout behindert den
        # Aufruf nicht. Laeuft auf dem Windows-Rechner, nicht in der Sandbox.
        d = Path(tempfile.mkdtemp())
        f = d / "big.mkv"
        f.write_bytes(b"x")
        tool = d / "mkvpropedit.bat"
        tool.write_text("@exit /b 0\n")
        with patch("ripper_py.core.postprocess.validate_media_output",
                   return_value=(True, "")):
            ok, err = add_stats_tags(
                f, str(tool), mkvmerge="mkvmerge", ffmpeg="ffmpeg")
        self.assertTrue(ok)
        self.assertEqual(err, "")

    def test_fehler_wird_gemeldet_statt_geworfen(self):
        # Auch wenn der Aufruf in der Umgebung scheitert (z.B. kein Windows):
        # niemals Exception nach aussen, immer (False, Meldung).
        d = Path(tempfile.mkdtemp())
        f = d / "x.mkv"
        f.write_bytes(b"x")
        tool = d / "mkvpropedit"
        tool.write_text("#!/bin/sh\nexit 0\n")
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
        ok, err = add_stats_tags(f, str(tool))
        self.assertIsInstance(ok, bool)
        self.assertIsInstance(err, str)


class TestEngineStatsFlag(unittest.TestCase):
    def test_default_an(self):
        eng = RipEngine(makemkv="x", mkvmerge="y", mkvpropedit="z",
                        on_progress=lambda p: None,
                        on_done=lambda ok, err, p: None,
                        on_log=lambda m, c=None: None)
        self.assertTrue(eng.write_stats_tags)   # Batch/Fremdnutzer: unveraendert

    def test_abschaltbar(self):
        eng = RipEngine(makemkv="x", mkvmerge="y", mkvpropedit="z",
                        on_progress=lambda p: None,
                        on_done=lambda ok, err, p: None,
                        on_log=lambda m, c=None: None)
        eng.write_stats_tags = False
        self.assertFalse(eng.write_stats_tags)

    def test_stats_inline_default_seriell(self):
        # Warteschlange/Fremdnutzer: Engine schreibt Tags weiterhin selbst
        # (seriell); NUR das Hauptfenster setzt stats_inline=False und
        # erledigt sie im Hintergrund.
        eng = RipEngine(makemkv="x", mkvmerge="y", mkvpropedit="z",
                        on_progress=lambda p: None,
                        on_done=lambda ok, err, p: None,
                        on_log=lambda m, c=None: None)
        self.assertTrue(eng.stats_inline)
        eng.stats_inline = False
        self.assertFalse(eng.stats_inline)


if __name__ == "__main__":
    unittest.main(verbosity=1)
