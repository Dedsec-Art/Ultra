# tests/test_hardening.py – Robustheits-/Sicherheits-Härtung:
# atomare Schreibvorgänge + DPAPI-Verschlüsselung der Geheimnisse.
# Aufruf: python -m unittest ripper_py.tests.test_hardening
# (Unter Windows wird zusätzlich der ECHTE DPAPI-Roundtrip getestet.)
import os
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ripper_py.core import config as config_mod
from ripper_py.core.config import (atomic_write_text, encrypt_secret,
                                   decrypt_secret, SECRET_KEYS, _ENC_PREFIX)


class TestAtomicWrite(unittest.TestCase):
    def test_schreibt_und_ueberschreibt(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sub" / "cfg.ini"
            self.assertIsNone(atomic_write_text(p, "a=1\nö=ü\n"))
            self.assertEqual(p.read_text(encoding="utf-8"), "a=1\nö=ü\n")
            self.assertIsNone(atomic_write_text(p, "neu=2\n"))
            self.assertEqual(p.read_text(encoding="utf-8"), "neu=2\n")

    def test_keine_tmp_reste(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.json"
            for _ in range(5):
                self.assertIsNone(atomic_write_text(p, "{}"))
            leftovers = [f for f in os.listdir(td) if f.endswith(".tmp")]
            self.assertEqual(leftovers, [])

    def test_wirft_nie(self):
        # Ungueltiger Pfad -> ebenfalls None statt Exception.
        self.assertIsNone(atomic_write_text("\0kaputt", "x"))

    def test_replace_fehler_laesst_alte_datei_intakt(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cfg.ini"
            p.write_text("alt=1\n", encoding="utf-8")
            with patch("os.replace", side_effect=OSError("gesperrt")):
                self.assertIsNone(atomic_write_text(p, "neu=2\n"))
            self.assertEqual(p.read_text(encoding="utf-8"), "alt=1\n")
            self.assertEqual(list(Path(td).glob("*.tmp")), [])


class TestSecrets(unittest.TestCase):
    def test_leer_und_wachen(self):
        self.assertEqual(encrypt_secret(""), "")
        self.assertEqual(decrypt_secret(""), "")
        # Nie doppelt verschluesseln:
        self.assertEqual(encrypt_secret(_ENC_PREFIX + "x"), _ENC_PREFIX + "x")
        # Klartext bleibt beim Entschluesseln unveraendert (Migration):
        self.assertEqual(decrypt_secret("klartext"), "klartext")
        # Kaputte/fremde enc-Werte -> leer, wirft nie:
        self.assertEqual(decrypt_secret("enc:QUJD"), "")
        self.assertEqual(decrypt_secret("enc:%%%"), "")

    def test_roundtrip(self):
        # Unter Windows: echter DPAPI-Roundtrip. Ohne DPAPI wird fail-closed
        # abgebrochen und niemals Klartext zurueckgegeben.
        enc = encrypt_secret("mein-geheimer-key-äöü")
        if os.name == "nt":
            self.assertIsNotNone(enc)
            self.assertTrue(enc.startswith(_ENC_PREFIX),
                            "Unter Windows muss DPAPI greifen")
            self.assertEqual(decrypt_secret(enc), "mein-geheimer-key-äöü")
        else:
            self.assertIsNone(enc)

    def test_dpapi_fehler_gibt_nie_klartext_zurueck(self):
        with patch.object(config_mod, "_dpapi", return_value=None):
            self.assertIsNone(encrypt_secret("streng-geheim"))

    def test_save_config_dpapi_fehler_belaesst_alte_ini(self):
        with tempfile.TemporaryDirectory() as td:
            ini = Path(td) / "ripper_config.ini"
            ini.write_text("vorhanden=ja\n", encoding="utf-8")
            with (patch.object(config_mod, "INI_FILE", ini),
                  patch.object(config_mod, "_dpapi", return_value=None)):
                self.assertFalse(config_mod.save_config({
                    "TmdbApiKey": "streng-geheim", "Theme": "dark"}))
            self.assertEqual(ini.read_text(encoding="utf-8"),
                             "vorhanden=ja\n")

    def test_save_config_akzeptiert_keinen_klartext_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            ini = Path(td) / "ripper_config.ini"
            ini.write_text("vorhanden=ja\n", encoding="utf-8")
            with (patch.object(config_mod, "INI_FILE", ini),
                  patch.object(config_mod, "encrypt_secret",
                               return_value="streng-geheim")):
                self.assertFalse(config_mod.save_config({
                    "TmdbApiKey": "streng-geheim"}))
            self.assertEqual(ini.read_text(encoding="utf-8"),
                             "vorhanden=ja\n")

    def test_secret_keys_katalog(self):
        for k in ("TmdbApiKey", "GoogleApiKey", "JellyfinApiKey",
                  "SubPass", "SubApiKey", "NotifyApprise", "BetaKey"):
            self.assertIn(k, SECRET_KEYS)


class TestConfigNeverThrow(unittest.TestCase):
    def test_save_config_bestaetigt_exakten_readback(self):
        with tempfile.TemporaryDirectory() as td:
            ini = Path(td) / "ripper_config.ini"
            with patch.object(config_mod, "INI_FILE", ini):
                self.assertTrue(config_mod.save_config({
                    "Theme": "dark", "Language": "de"}))
            self.assertEqual(ini.read_text(encoding="utf-8"),
                             "Theme=dark\nLanguage=de\n")

    def test_save_config_erkennt_stillen_atomarfehler(self):
        with tempfile.TemporaryDirectory() as td:
            ini = Path(td) / "ripper_config.ini"
            ini.write_text("Theme=alt\n", encoding="utf-8")
            with (patch.object(config_mod, "INI_FILE", ini),
                  patch.object(config_mod, "atomic_write_text",
                               return_value=None)):
                self.assertFalse(config_mod.save_config({"Theme": "dark"}))
            self.assertEqual(ini.read_text(encoding="utf-8"), "Theme=alt\n")

    def test_save_config_wirft_bei_unlesbarer_ini_nie(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(config_mod, "INI_FILE", Path(td)):
                self.assertFalse(config_mod.save_config({"Theme": "dark"}))

    def test_gesperrte_ini_liefert_vollstaendige_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            # Ein Verzeichnis existiert, kann aber nicht als INI gelesen werden.
            with patch.object(config_mod, "INI_FILE", Path(td)):
                cfg = config_mod.load_config()
        self.assertEqual(cfg, config_mod.DEFAULTS)

    def test_history_mit_falscher_json_form_wirft_nie(self):
        with tempfile.TemporaryDirectory() as td:
            history = Path(td) / "rip_history.json"
            history.write_text('{"kein": "array"}', encoding="utf-8")
            with patch.object(config_mod, "HIST_FILE", history):
                self.assertEqual(config_mod.load_history(), [])
                self.assertIsNone(config_mod.append_history(
                    {"output": "episode.mkv"}))
            self.assertEqual(
                json.loads(history.read_text(encoding="utf-8")),
                [{"output": "episode.mkv"}])

    def test_nicht_serialisierbare_history_wirft_nie(self):
        with tempfile.TemporaryDirectory() as td:
            history = Path(td) / "rip_history.json"
            with patch.object(config_mod, "HIST_FILE", history):
                self.assertIsNone(config_mod.append_history(
                    {"kaputt": object()}))
            self.assertFalse(history.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
