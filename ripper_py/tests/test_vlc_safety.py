"""Datenverlust-Regressions fuer den VLC-Notfall-Rip."""
import re
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ripper_py.core import vlc_helper


def _stage_from_cmd(cmd):
    sout = cmd[cmd.index("--sout") + 1]
    match = re.search(r'dst="([^"]+)"', sout)
    if not match:
        raise AssertionError("kein VLC-Staging-Ziel")
    return Path(match.group(1))


class TestVlcFallbackSafety(unittest.TestCase):
    def _run(self, root, output, fake_run, validation=(True, ""),
             callback_probe=None):
        tool = Path(root) / "vlc.exe"
        tool.write_bytes(b"tool")
        done = threading.Event()
        result = []

        def on_done(ok, error):
            if callback_probe is not None:
                callback_probe()
            result.append((ok, error))
            done.set()

        with patch.object(vlc_helper.subprocess, "run", side_effect=fake_run), \
             patch.object(vlc_helper, "_validate_vlc_output",
                          side_effect=(validation if callable(validation)
                                       else lambda *_args: validation)):
            vlc_helper.vlc_rip_async(
                str(tool), "dvd:///D:", output, on_done,
                mkvmerge="mkvmerge", ffmpeg="ffmpeg")
            self.assertTrue(done.wait(3), "VLC-Worker meldete keinen Abschluss")
        self.assertEqual(len(result), 1)
        return result[0]

    def test_vorhandenes_ziel_bleibt_bytegenau_unveraendert(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "film.mkv"
            output.write_bytes(b"valuable-original")
            runner = Mock()

            ok, error = self._run(td, output, runner)

            self.assertFalse(ok)
            self.assertIn("existiert", error)
            self.assertEqual(output.read_bytes(), b"valuable-original")
            runner.assert_not_called()

    def test_nonzero_exit_wird_nie_nach_groesse_als_erfolg_gemeldet(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "film.mkv"

            def runner(cmd, **_kwargs):
                stage = _stage_from_cmd(cmd)
                stage.write_bytes(b"X" * (6 * 1024 * 1024))
                return SimpleNamespace(returncode=2, stdout="", stderr="failed")

            hidden_at_callback = []
            ok, error = self._run(
                td, output, runner,
                callback_probe=lambda: hidden_at_callback.extend(
                    Path(td).glob(".*.vlc-*")))

            self.assertFalse(ok)
            self.assertIn("Exit 2", error)
            self.assertFalse(output.exists())
            self.assertFalse(hidden_at_callback)
            retained = list(Path(td).glob("film.vlc-recovery-*.mkv"))
            self.assertEqual(len(retained), 1)

    def test_spaetes_fremdziel_wird_nicht_ueberschrieben(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "film.mkv"
            payload = b"valid-staged-mkv"

            def runner(cmd, **_kwargs):
                _stage_from_cmd(cmd).write_bytes(payload)
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            def validate(*_args):
                output.write_bytes(b"late-foreign-good-file")
                return True, ""

            ok, error = self._run(td, output, runner, validation=validate)

            self.assertFalse(ok)
            self.assertIn("waehrend", error)
            self.assertEqual(output.read_bytes(), b"late-foreign-good-file")
            retained = list(Path(td).glob("film.vlc-recovery-*.mkv"))
            self.assertEqual(len(retained), 1)
            self.assertEqual(retained[0].read_bytes(), payload)

    def test_validierte_ausgabe_wird_no_clobber_veroeffentlicht(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "film.mkv"
            payload = b"validated-mkv"

            def runner(cmd, **_kwargs):
                _stage_from_cmd(cmd).write_bytes(payload)
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            hidden_at_callback = []
            ok, error = self._run(
                td, output, runner,
                callback_probe=lambda: hidden_at_callback.extend(
                    Path(td).glob(".*.vlc-*")))

            self.assertTrue(ok)
            self.assertEqual(error, "")
            self.assertEqual(output.read_bytes(), payload)
            self.assertFalse(hidden_at_callback)
            self.assertFalse(list(Path(td).glob(".*.vlc-*")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
