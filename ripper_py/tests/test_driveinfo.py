# tests/test_driveinfo.py – reiner Parser der MakeMKV-Robot-Ausgabe für die
# Laufwerks-Info (Modell · Firmware · LibreDrive · MakeMKV-Version).
import unittest

from ripper_py.core.driveinfo import parse_drive_details


# Vollständig synthetische makemkvcon --robot info-Ausgabe.
_SAMPLE = (
    'MSG:1005,0,1,"MakeMKV v1.18.4 win(x64-release) started","%1 started","MakeMKV v1.18.4 win(x64-release)"\n'
    'DRV:0,2,999,12,"EXAMPLE BD-RE DRIVE 1.00","EXAMPLE_S1_D1","D:"\n'
    'MSG:3007,0,2,"Using LibreDrive mode (v06.3)","...","..."\n'
    'DRV:1,256,999,0,"","",""\n'
    'TCOUNT:6\n'
)


class TestParseDriveDetails(unittest.TestCase):
    def test_modell_firmware_version_libredrive(self):
        d = parse_drive_details(_SAMPLE)
        self.assertEqual(d["model"], "EXAMPLE BD-RE DRIVE 1.00")
        self.assertEqual(d["firmware"], "1.00")
        self.assertEqual(d["makemkv_ver"], "1.18.4")
        self.assertTrue(d["raw_libre"])
        self.assertIn("LibreDrive", d["libredrive"])

    def test_leeres_erstes_drive_wird_uebersprungen(self):
        raw = ('DRV:0,256,999,0,"",""\n'
               'DRV:1,2,999,12,"ASUS BW-16D1HT 3.10","DISC","E:"\n')
        d = parse_drive_details(raw)
        self.assertEqual(d["model"], "ASUS BW-16D1HT 3.10")
        self.assertEqual(d["firmware"], "3.10")

    def test_ohne_libredrive_meldung(self):
        raw = 'DRV:0,2,999,12,"Pioneer BDR-XD08 1.00","X","F:"\n'
        d = parse_drive_details(raw)
        self.assertFalse(d["raw_libre"])
        self.assertEqual(d["libredrive"], "")
        self.assertEqual(d["model"], "Pioneer BDR-XD08 1.00")

    def test_wachen(self):
        self.assertEqual(parse_drive_details("")["model"], "")
        self.assertEqual(parse_drive_details(None)["model"], "")
        d = parse_drive_details("nur muell ohne DRV oder MSG")
        self.assertEqual(d["model"], "")
        self.assertFalse(d["raw_libre"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
