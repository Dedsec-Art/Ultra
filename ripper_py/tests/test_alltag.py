# tests/test_alltag.py – Beweise fuer die Alltags-Haertung:
# Windows-sichere Dateinamen, 260-Zeichen-Grenze, Log-Rotation, Standby-Puls.
#
# Start:  python -m unittest ripper_py.tests.test_alltag
import os
import sys
import tempfile
import unittest
from pathlib import Path

from ripper_py.core.utils import safe_filename, fit_path, build_output_path
from ripper_py.core import powerguard


class TestSafeFilename(unittest.TestCase):
    def test_ungueltige_zeichen_wie_bisher(self):
        self.assertEqual(safe_filename(
            "Example: Feature?"), "Example Feature")

    def test_steuerzeichen_entfernt(self):
        self.assertEqual(safe_filename("Titel\x00mit\x1fMuell\n"), "TitelmitMuell")

    def test_reservierte_namen_entschaerft(self):
        for bad in ("CON", "nul", "Aux", "COM1", "lpt9"):
            out = safe_filename(bad)
            self.assertTrue(out.startswith("_"), f"{bad} -> {out}")
        # ...auch mit "Endung" (NUL.irgendwas ist genauso illegal)
        self.assertEqual(safe_filename("NUL.backup"), "_NUL.backup")

    def test_normale_namen_unveraendert(self):
        self.assertEqual(
            safe_filename("Example Series"), "Example Series")
        self.assertEqual(
            safe_filename("Sample Documentary"), "Sample Documentary")

    def test_laenge_begrenzt(self):
        self.assertEqual(len(safe_filename("x" * 500)), 140)

    def test_leer_wird_unbekannt(self):
        self.assertEqual(safe_filename("???"), "Unbekannt")
        self.assertEqual(safe_filename(""), "Unbekannt")


class TestFitPath(unittest.TestCase):
    def test_kurzer_pfad_unveraendert(self):
        p = Path(r"C:\Serien\Foo\S01E01 - Pilot.mkv")
        self.assertEqual(fit_path(p), p)

    def test_langer_pfad_gekuerzt_endung_bleibt(self):
        p = Path(r"C:\Serien") / ("S01E01 - " + "Sehr langer Episodentitel " * 20 + ".mkv")
        out = fit_path(p)
        self.assertLessEqual(len(str(out)), 240)
        self.assertEqual(out.suffix, ".mkv")
        self.assertEqual(out.parent, p.parent)
        self.assertTrue(out.name.startswith("S01E01 - "))

    def test_build_output_path_haelt_grenze(self):
        cfg = {"OutputFolder": r"C:\Media\Testausgabe\Meine Serien Sammlung",
               "FolderFormat": "Jellyfin"}
        titel = "Die unglaublich lange Episode " * 8
        p = build_output_path(cfg, "Eine Serie mit sehr langem Namen der Art wie Anime sie haben",
                              "2024", 1, 1, titel, "Serie")
        self.assertLessEqual(len(str(p)), 240)
        self.assertEqual(p.suffix, ".mkv")

    def test_reservierter_episodentitel_im_pfad(self):
        cfg = {"OutputFolder": r"C:\V", "FolderFormat": "Jellyfin"}
        p = build_output_path(cfg, "Serie", "2024", 1, 3, "Aux", "Serie")
        self.assertEqual(p.name, "S01E03 - _Aux.mkv")


class TestTrimLog(unittest.TestCase):
    def test_grosses_log_wird_gekappt(self):
        from ripper_py.core.config import _trim_log
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "err.log")
            with open(f, "w", encoding="utf-8") as fh:
                for i in range(20000):
                    fh.write(f"[04.07.2026] Fehlermeldung Nummer {i} mit etwas Text dahinter\n")
            self.assertGreater(os.path.getsize(f), 512 * 1024)
            _trim_log(f)
            with open(f, encoding="utf-8") as fh:
                lines = fh.readlines()
            self.assertEqual(len(lines), 400)
            self.assertIn("19999", lines[-1])   # die NEUESTEN bleiben

    def test_kleines_log_bleibt(self):
        from ripper_py.core.config import _trim_log
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "err.log")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("zeile\n" * 10)
            _trim_log(f)
            with open(f, encoding="utf-8") as fh:
                self.assertEqual(len(fh.readlines()), 10)

    def test_fehlende_datei_wirft_nie(self):
        from ripper_py.core.config import _trim_log
        _trim_log(os.path.join(
            tempfile.gettempdir(), "gibt_es_nicht_ultra.log"))


class TestPowerguard(unittest.TestCase):
    def test_pulse_wirft_nie(self):
        r = powerguard.pulse_awake()
        if sys.platform.startswith("win"):
            self.assertTrue(r)     # unter Windows muss der Puls ankommen
        else:
            self.assertFalse(r)    # sonst stiller No-Op

    def test_konstante(self):
        self.assertEqual(powerguard.ES_SYSTEM_REQUIRED, 0x00000001)


if __name__ == "__main__":
    unittest.main(verbosity=1)
