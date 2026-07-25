# tests/test_drive_speed.py – MakeMKV-Laufwerks-Tempo (app_DriveSpeed).
# Leer = Maximum (nichts anfassen), Wert = genau einmal geschrieben,
# vorhandener Wert bleibt bei leer erhalten. Testet write_settings gegen
# ein temporaeres APPDATA (kein Mock noetig).
import os
import tempfile
import unittest
from pathlib import Path

from ripper_py.core import settings as S


class TestDriveSpeed(unittest.TestCase):
    def setUp(self):
        self._appdata = tempfile.mkdtemp()
        self._old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self._appdata

    def tearDown(self):
        if self._old is not None:
            os.environ["APPDATA"] = self._old

    def _read(self):
        p = Path(self._appdata) / "MakeMKV" / "settings.conf"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    def test_leer_schreibt_kein_drivespeed(self):
        self.assertTrue(S.write_settings(drive_speed=""))
        self.assertNotIn("app_DriveSpeed", self._read())

    def test_wert_wird_genau_einmal_geschrieben(self):
        self.assertTrue(S.write_settings(drive_speed="0=8"))
        c = self._read()
        self.assertEqual(c.count("app_DriveSpeed"), 1)
        self.assertIn("app_DriveSpeed = 0=8", c)

    def test_vorhandener_wert_bleibt_bei_leer(self):
        # Nutzer hat manuell etwas gesetzt -> bei "leer" NICHT wegnehmen
        p = Path(self._appdata) / "MakeMKV"
        p.mkdir(parents=True, exist_ok=True)
        (p / "settings.conf").write_text("app_DriveSpeed = 0=24\n", encoding="utf-8")
        self.assertTrue(S.write_settings(drive_speed=""))
        self.assertIn("app_DriveSpeed = 0=24", self._read())

    def test_wert_ersetzt_vorhandenen(self):
        p = Path(self._appdata) / "MakeMKV"
        p.mkdir(parents=True, exist_ok=True)
        (p / "settings.conf").write_text("app_DriveSpeed = 0=99\n", encoding="utf-8")
        self.assertTrue(S.write_settings(drive_speed="0=8"))
        c = self._read()
        self.assertEqual(c.count("app_DriveSpeed"), 1)
        self.assertIn("app_DriveSpeed = 0=8", c)
        self.assertNotIn("0=99", c)

    def test_standard_keys_weiterhin_da(self):
        S.write_settings(sel_string="+sel:all", drive_speed="0=8")
        c = self._read()
        self.assertIn("app_BDRipSpeed = 0", c)
        self.assertIn("app_DefaultSelectionString = +sel:all", c)


class TestEngineDriveSpeedAttr(unittest.TestCase):
    def test_engine_hat_drive_speed_default_leer(self):
        from ripper_py.core.engine import RipEngine
        eng = RipEngine(makemkv="x", mkvmerge="y", mkvpropedit="z",
                        on_progress=lambda p: None,
                        on_done=lambda ok, err, p: None,
                        on_log=lambda m, c=None: None)
        self.assertEqual(eng.drive_speed, "")


if __name__ == "__main__":
    unittest.main(verbosity=1)
