"""Java-Konfiguration darf die Rip-Settings-Transaktion nicht blockieren."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from ripper_py.core import makemkv_java, settings


class TestMakeMkvJavaSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.tmp.name

    def tearDown(self):
        if self.old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old_appdata
        self.tmp.cleanup()

    def test_java_edit_nutzt_eigenes_backup_und_atomaren_write(self):
        config = Path(self.tmp.name) / "MakeMKV" / "settings.conf"
        config.parent.mkdir(parents=True)
        original = b"app_DefaultSelectionString = +sel:all\n"
        config.write_bytes(original)
        java = Path(self.tmp.name) / "Java" / "bin" / "javaw.exe"
        java.parent.mkdir(parents=True)
        java.write_bytes(b"tool")

        ok, msg = makemkv_java.set_makemkv_java(
            str(java), only_if_missing=False, skip_if_running=False)

        self.assertTrue(ok, msg)
        self.assertFalse(settings.get_backup_path().exists())
        persistent_backup = config.with_name("settings.conf.before-java.bak")
        self.assertEqual(persistent_backup.read_bytes(), original)
        self.assertIn(str(java).replace("\\", "/"),
                      config.read_text(encoding="utf-8"))
        # Die kurzlebige Rip-Transaktion bleibt danach weiterhin startbar.
        self.assertTrue(settings.backup_settings())
        self.assertTrue(settings.restore_settings())

    def test_atomarer_fehler_laesst_original_unveraendert(self):
        config = Path(self.tmp.name) / "MakeMKV" / "settings.conf"
        config.parent.mkdir(parents=True)
        original = b"original\n"
        config.write_bytes(original)
        java = Path(self.tmp.name) / "java.exe"
        java.write_bytes(b"tool")

        with patch.object(settings, "_atomic_write_bytes", return_value=False):
            ok, _msg = makemkv_java.set_makemkv_java(
                str(java), only_if_missing=False, skip_if_running=False)

        self.assertFalse(ok)
        self.assertEqual(config.read_bytes(), original)

    def test_java_edit_respektiert_fremden_live_rip_owner(self):
        config = Path(self.tmp.name) / "MakeMKV" / "settings.conf"
        config.parent.mkdir(parents=True)
        original = b"app_DefaultSelectionString = +sel:all\n"
        config.write_bytes(original)
        java = Path(self.tmp.name) / "java.exe"
        java.write_bytes(b"tool")
        ready = threading.Event()
        release = threading.Event()
        owner_results = []

        def _rip_owner():
            owner_results.append(settings.backup_settings())
            ready.set()
            release.wait(3)
            owner_results.append(settings.restore_settings())

        thread = threading.Thread(target=_rip_owner)
        thread.start()
        self.assertTrue(ready.wait(3))
        try:
            ok, msg = makemkv_java.set_makemkv_java(
                str(java), only_if_missing=False, skip_if_running=False)
            self.assertFalse(ok)
            self.assertIn("Rip", msg)
            self.assertEqual(config.read_bytes(), original)
        finally:
            release.set()
            thread.join(3)

        self.assertEqual(owner_results, [True, True])
        self.assertFalse(settings.has_backup())


if __name__ == "__main__":
    unittest.main(verbosity=2)
