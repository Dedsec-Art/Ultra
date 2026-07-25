"""Sicherheitsregressionen fuer Ausgabepfade und Speicherplatzpruefung."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ripper_py.core import utils


class TestDiskSpaceFailClosed(unittest.TestCase):
    def test_os_fehler_ist_unbekannt_und_nicht_sicher(self):
        with patch.object(utils.shutil, "disk_usage",
                          side_effect=OSError("Laufwerk nicht erreichbar")):
            self.assertEqual(utils.check_disk_space(Path.cwd(), 1024),
                             (False, -1))

    def test_erfolgs_und_knappheitsfall_behalten_den_vertrag(self):
        with patch.object(utils.shutil, "disk_usage",
                          return_value=SimpleNamespace(free=100)):
            self.assertEqual(utils.check_disk_space(Path.cwd(), 100),
                             (True, 100))
            self.assertEqual(utils.check_disk_space(Path.cwd(), 101),
                             (False, 100))

    def test_ungueltiger_bedarf_wirft_nie(self):
        self.assertEqual(utils.check_disk_space(Path.cwd(), "keine-zahl"),
                         (False, -1))
        self.assertEqual(utils.check_disk_space(Path.cwd(), -1),
                         (False, -1))


class TestCustomPatternContainment(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name) / "Ausgabe"
        self.base.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _film(self, pattern):
        return utils.build_output_path({
            "OutputFolder": str(self.base),
            "FolderFormat": "Custom",
            "CustomPattern": pattern,
        }, "Film", "2024", 1, 1, "", "Film")

    def _assert_inside(self, path):
        path.resolve(strict=False).relative_to(self.base.resolve(strict=False))

    def test_normale_unterordner_mit_beiden_separatoren_bleiben_erhalten(self):
        windows_style = self._film(
            r"Archiv\{name}\{name} ({year}).mkv")
        self.assertEqual(windows_style,
                         self.base / "Archiv" / "Film" / "Film (2024).mkv")
        self._assert_inside(windows_style)

        posix_style = self._film(
            "Archiv/{name}/{name} ({year}).mkv")
        self.assertEqual(posix_style, windows_style)

    def test_serienplatzhalter_und_unterordner_funktionieren(self):
        result = utils.build_output_path({
            "OutputFolder": str(self.base),
            "FolderFormat": "Custom",
            "CustomPattern": r"Serien\{serie}\S{s:02d}\{ep} - {titel}.mkv",
        }, "Meine Serie", "", 2, 3, "Pilot: Start", "Serie")
        self.assertEqual(
            result,
            self.base / "Serien" / "Meine Serie" / "S02" /
            "S02E03 - Pilot Start.mkv")
        self._assert_inside(result)

    def test_traversal_absolute_pfade_laufwerke_und_ads_fallen_zurueck(self):
        outside = Path(self._tmp.name) / "ausserhalb" / "boese.mkv"
        unsafe_patterns = [
            r"..\ausserhalb\boese.mkv",
            "../ausserhalb/boese.mkv",
            r"sicher\..\ausserhalb\boese.mkv",
            str(outside),
            "/tmp/boese.mkv",
            r"\Windows\Temp\boese.mkv",
            r"C:\Windows\Temp\boese.mkv",
            r"D:relativ\boese.mkv",
            r"\\server\share\boese.mkv",
            r"\\?\C:\Windows\Temp\boese.mkv",
            r"ordner\datei.mkv:geheimer-stream",
            r"CON\boese.mkv",
            "ordner/",
        ]
        fallback = self.base / "Film (2024)" / "Film (2024).mkv"
        for pattern in unsafe_patterns:
            with self.subTest(pattern=pattern):
                result = self._film(pattern)
                self.assertEqual(result, fallback)
                self._assert_inside(result)

    def test_symlink_oder_junction_nach_draussen_wird_erkannt(self):
        outside = Path(self._tmp.name) / "ausserhalb"
        outside.mkdir()
        link = self.base / "link"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Verzeichnis-Symlinks sind hier nicht erlaubt")

        result = self._film(r"link\boese.mkv")
        self.assertEqual(result,
                         self.base / "Film (2024)" / "Film (2024).mkv")
        self._assert_inside(result)

    def test_kaputte_eingaben_werfen_nie(self):
        result = utils.build_output_path(
            None, None, None, "x", object(), None, object())
        self.assertIsInstance(result, Path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
