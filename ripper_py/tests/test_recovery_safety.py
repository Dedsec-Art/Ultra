"""Regressionstests fuer fail-closed Crash-Recovery und Journalvertrag."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ripper_py.core import config
from ripper_py.core import recovery
from ripper_py import ripper
from ripper_py.gui import main_window
from ripper_py.gui.main_window import RipperApp


class TestProgressContract(unittest.TestCase):
    def test_save_progress_bestaetigt_nur_echten_readback(self):
        with tempfile.TemporaryDirectory() as td:
            progress = Path(td) / "progress.json"
            payload = {"output": "episode.mkv", "owner_pid": 123}
            with patch.object(config, "PROG_FILE", progress):
                self.assertTrue(config.save_progress(payload))
                self.assertEqual(config.load_progress(), payload)

    def test_ungueltiges_journal_wird_nicht_ueberschrieben(self):
        with tempfile.TemporaryDirectory() as td:
            progress = Path(td) / "progress.json"
            original = b'{"abgebrochen": '
            progress.write_bytes(original)
            with patch.object(config, "PROG_FILE", progress):
                self.assertEqual(config.load_progress_state(),
                                 (True, False, {}))
                self.assertFalse(config.save_progress({"output": "neu.mkv"}))
                self.assertEqual(progress.read_bytes(), original)

    def test_initiales_journal_ueberschreibt_kein_gueltiges_journal(self):
        with tempfile.TemporaryDirectory() as td:
            progress = Path(td) / "progress.json"
            original = b'{"output":"alt.mkv"}'
            progress.write_bytes(original)
            with patch.object(config, "PROG_FILE", progress):
                self.assertFalse(config.save_progress({"output": "neu.mkv"}))
                self.assertEqual(progress.read_bytes(), original)

    def test_journal_update_verlangt_exakten_vorgaenger(self):
        with tempfile.TemporaryDirectory() as td:
            progress = Path(td) / "progress.json"
            initial = {"output": "episode.mkv", "owner_pid": 123}
            updated = dict(initial, precommit_backup="episode.original.mkv")
            with patch.object(config, "PROG_FILE", progress):
                self.assertTrue(config.save_progress(initial))
                before = progress.read_bytes()
                self.assertFalse(config.save_progress(
                    updated, expected={"output": "fremd.mkv"}))
                self.assertEqual(progress.read_bytes(), before)
                self.assertTrue(config.save_progress(updated, expected=initial))
                self.assertEqual(config.load_progress(), updated)

    def test_save_progress_meldet_stillen_atomarfehler(self):
        with tempfile.TemporaryDirectory() as td:
            progress = Path(td) / "progress.json"
            with patch.object(config, "PROG_FILE", progress), \
                 patch.object(config, "atomic_write_text", return_value=None):
                self.assertFalse(config.save_progress({"output": "x"}))

    def test_truthy_skalar_json_bleibt_als_ungueltig_sichtbar(self):
        with tempfile.TemporaryDirectory() as td:
            progress = Path(td) / "progress.json"
            progress.write_text('"corrupt-but-valid-json"', encoding="utf-8")
            with patch.object(config, "PROG_FILE", progress):
                self.assertEqual(config.load_progress_state(),
                                 (True, False, {}))
                self.assertTrue(config.load_progress())

    def test_clear_progress_wirft_bei_lock_nie(self):
        fake_path = SimpleNamespace(
            exists=lambda: True,
            unlink=Mock(side_effect=PermissionError("locked")))
        with patch.object(config, "PROG_FILE", fake_path):
            self.assertFalse(config.clear_progress())


class TestCrashRecoverySafety(unittest.TestCase):
    def setUp(self):
        # Vorhandene Recovery-Szenarien modellieren ein beweisbar verwaistes
        # Journal. Eigene Tests unten decken lebende/unpruefbare Owner ab.
        self._owner_patch = patch.object(
            recovery, "journal_owner_state", return_value=False)
        self._owner_patch.start()

    def tearDown(self):
        self._owner_patch.stop()

    @staticmethod
    def _fake(logs):
        return SimpleNamespace(
            _log=lambda message, color=None: logs.append((message, color)))

    def test_skalarer_progress_crasht_app_start_nicht(self):
        logs = []
        with patch.object(config, "load_progress",
                          return_value="corrupt-but-valid-json"), \
             patch.object(main_window, "has_backup", return_value=False):
            RipperApp._check_crash_recovery(self._fake(logs))

    def test_nicht_entferntes_jobdir_behaelt_journal(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / "episode.mkv"
            tmp = root / "_tmp_rip" / "job-locked"
            tmp.mkdir(parents=True)
            (tmp / "partial.mkv").write_bytes(b"payload")
            progress = {"output": str(output), "tmp_dir": str(tmp)}
            clear = Mock(return_value=True)
            logs = []

            with patch.object(config, "load_progress", return_value=progress), \
                 patch.object(config, "clear_progress", clear), \
                 patch.object(main_window, "has_backup", return_value=False), \
                 patch.object(main_window.messagebox, "askyesno",
                              return_value=True), \
                 patch.object(main_window.os, "rename", return_value=None):
                RipperApp._check_crash_recovery(self._fake(logs))

            self.assertEqual((tmp / "partial.mkv").read_bytes(), b"payload")
            clear.assert_not_called()
            self.assertTrue(any("Journal bleibt erhalten" in message
                                for message, _color in logs))

    def test_journalisierte_mkvs_werden_vor_cleanup_sichtbar_gesichert(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / "episode.mkv"
            tmp = root / "_tmp_rip" / "job-crash"
            tmp.mkdir(parents=True)
            raw = tmp / "source.mkv"
            partial = root / ".episode.token.partial.mkv"
            raw.write_bytes(b"recoverable raw")
            partial.write_bytes(b"recoverable partial")
            progress = {
                "output": str(output), "tmp_dir": str(tmp),
                "partial_output": str(partial),
            }
            clear = Mock(return_value=True)
            logs = []

            with patch.object(config, "load_progress", return_value=progress), \
                 patch.object(config, "clear_progress", clear), \
                 patch.object(main_window, "has_backup", return_value=False), \
                 patch.object(main_window.messagebox, "askyesno",
                              return_value=True):
                RipperApp._check_crash_recovery(self._fake(logs))

            recovered_files = list(root.glob("episode.recovery-partial-*.mkv"))
            recovered_dirs = list(root.glob("episode.recovery-work-*"))
            self.assertEqual(len(recovered_files), 1)
            self.assertEqual(len(recovered_dirs), 1)
            self.assertEqual(recovered_files[0].read_bytes(),
                             b"recoverable partial")
            self.assertEqual((recovered_dirs[0] / "source.mkv").read_bytes(),
                             b"recoverable raw")
            self.assertFalse(tmp.exists())
            self.assertFalse(partial.exists())
            clear.assert_called_once_with()

    def test_precommit_original_wird_bei_freiem_ziel_restauriert(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / "episode.mkv"
            tmp = root / "_tmp_rip" / "job-crash"
            backup = root / ("episode.ultra-original-"
                             + "a" * 32 + ".mkv")
            backup.write_bytes(b"previous confirmed output")
            st = backup.stat()
            identity = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns]
            progress = {
                "output": str(output), "tmp_dir": str(tmp),
                "partial_output": str(root / ".episode.x.partial.mkv"),
                "precommit_backup": str(backup),
                "output_expected_identity": identity,
            }
            clear = Mock(return_value=True)
            logs = []

            with patch.object(config, "load_progress", return_value=progress), \
                 patch.object(config, "clear_progress", clear), \
                 patch.object(main_window, "has_backup", return_value=False), \
                 patch.object(main_window.messagebox, "askyesno",
                              return_value=True):
                RipperApp._check_crash_recovery(self._fake(logs))

            self.assertEqual(output.read_bytes(), b"previous confirmed output")
            self.assertFalse(backup.exists())
            clear.assert_called_once_with()
            self.assertTrue(any("wiederhergestellt" in message
                                for message, _color in logs))

    def test_precommit_original_bleibt_neben_inzwischen_belegtem_ziel(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / "episode.mkv"
            output.write_bytes(b"new or foreign winner")
            tmp = root / "_tmp_rip" / "job-crash"
            backup = root / ("episode.ultra-original-"
                             + "b" * 32 + ".mkv")
            backup.write_bytes(b"previous confirmed output")
            st = backup.stat()
            progress = {
                "output": str(output), "tmp_dir": str(tmp),
                "partial_output": str(root / ".episode.x.partial.mkv"),
                "precommit_backup": str(backup),
                "output_expected_identity": [
                    st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns],
            }
            clear = Mock(return_value=True)
            logs = []

            with patch.object(config, "load_progress", return_value=progress), \
                 patch.object(config, "clear_progress", clear), \
                 patch.object(main_window, "has_backup", return_value=False), \
                 patch.object(main_window.messagebox, "askyesno",
                              return_value=True):
                RipperApp._check_crash_recovery(self._fake(logs))

            self.assertEqual(output.read_bytes(), b"new or foreign winner")
            kept = list(root.glob("episode.recovery-original-*.mkv"))
            self.assertEqual(len(kept), 1)
            self.assertEqual(kept[0].read_bytes(),
                             b"previous confirmed output")
            self.assertFalse(backup.exists())
            clear.assert_called_once_with()

    def test_precommit_mit_falscher_identitaet_bleibt_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / "episode.mkv"
            backup = root / ("episode.ultra-original-"
                             + "c" * 32 + ".mkv")
            backup.write_bytes(b"do not touch")
            progress = {
                "output": str(output),
                "tmp_dir": str(root / "_tmp_rip" / "job-crash"),
                "partial_output": str(root / ".episode.x.partial.mkv"),
                "precommit_backup": str(backup),
                "output_expected_identity": [1, 2, 3, 4],
            }
            clear = Mock(return_value=True)
            logs = []

            with patch.object(config, "load_progress", return_value=progress), \
                 patch.object(config, "clear_progress", clear), \
                 patch.object(main_window, "has_backup", return_value=False), \
                 patch.object(main_window.messagebox, "askyesno",
                              return_value=True):
                RipperApp._check_crash_recovery(self._fake(logs))

            self.assertEqual(backup.read_bytes(), b"do not touch")
            self.assertFalse(output.exists())
            clear.assert_not_called()
            self.assertTrue(any("Dateiidentität" in message
                                for message, _color in logs))

    def test_gesperrtes_journal_wirft_nicht_und_bleibt_sichtbar(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            progress = {
                "output": str(root / "episode.mkv"),
                "tmp_dir": str(root / "_tmp_rip" / "job-missing"),
            }
            logs = []
            with patch.object(config, "load_progress", return_value=progress), \
                 patch.object(config, "clear_progress", return_value=False), \
                 patch.object(main_window, "has_backup", return_value=False), \
                 patch.object(main_window.messagebox, "askyesno",
                              return_value=True):
                RipperApp._check_crash_recovery(self._fake(logs))

            self.assertTrue(any("journal" in message.lower()
                                and "nicht entfernt" in message
                                for message, _color in logs))

    def test_abgelehnte_recovery_veraendert_keine_arbeitsdaten(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / "episode.mkv"
            tmp = root / "_tmp_rip" / "job-live"
            tmp.mkdir(parents=True)
            raw = tmp / "source.mkv"
            raw.write_bytes(b"live rip")
            progress = {"output": str(output), "tmp_dir": str(tmp)}
            clear = Mock(return_value=True)
            logs = []

            with patch.object(config, "load_progress", return_value=progress), \
                 patch.object(config, "clear_progress", clear), \
                 patch.object(main_window, "has_backup", return_value=False), \
                 patch.object(main_window.messagebox, "askyesno",
                              return_value=False), \
                 patch.object(main_window.shutil, "rmtree") as rmtree:
                RipperApp._check_crash_recovery(self._fake(logs))

            self.assertEqual(raw.read_bytes(), b"live rip")
            rmtree.assert_not_called()
            clear.assert_not_called()

    def test_lebender_owner_wird_nie_gefragt_oder_veraendert(self):
        progress = {
            "output": "episode.mkv", "tmp_dir": "_tmp_rip/job-live",
            "owner_pid": 42, "owner_process_start": "win:123",
        }
        logs = []
        with patch.object(recovery, "journal_owner_state", return_value=True), \
             patch.object(config, "load_progress", return_value=progress), \
             patch.object(main_window.messagebox, "askyesno") as ask, \
             patch.object(config, "clear_progress") as clear:
            RipperApp._check_crash_recovery(self._fake(logs))
        ask.assert_not_called()
        clear.assert_not_called()
        self.assertTrue(any("läuft noch" in message for message, _ in logs))

    def test_unpruefbarer_owner_bleibt_fail_closed(self):
        progress = {
            "output": "episode.mkv", "tmp_dir": "_tmp_rip/job-legacy",
            "owner_pid": 42,
        }
        logs = []
        with patch.object(recovery, "journal_owner_state", return_value=None), \
             patch.object(config, "load_progress", return_value=progress), \
             patch.object(main_window.messagebox, "askyesno") as ask, \
             patch.object(main_window.messagebox, "showwarning") as warning, \
             patch.object(config, "clear_progress") as clear:
            RipperApp._check_crash_recovery(self._fake(logs))
        ask.assert_not_called()
        clear.assert_not_called()
        warning.assert_called_once()

    def test_recovery_rename_ueberschreibt_keinen_race_gewinner(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "source.mkv"
            destination = root / "episode.recovery-partial-fixed.mkv"
            source.write_bytes(b"recoverable")
            real_rename = main_window.os.rename

            def _race(src, dst):
                Path(dst).write_bytes(b"existing winner")
                return real_rename(src, dst)

            with patch.object(main_window.os, "name", "nt"), \
                 patch.object(main_window.os, "rename", side_effect=_race):
                ok = main_window._move_recovery_no_clobber(
                    source, destination)

            self.assertFalse(ok)
            self.assertEqual(source.read_bytes(), b"recoverable")
            self.assertEqual(destination.read_bytes(), b"existing winner")

    def test_tk_fehler_verlaesst_recovery_methode_nicht(self):
        fake = SimpleNamespace(_log=Mock(side_effect=RuntimeError("log kaputt")))
        with patch.object(config, "load_progress", return_value={
                "output": "episode.mkv", "tmp_dir": "_tmp_rip/job-x"}), \
             patch.object(main_window.messagebox, "askyesno",
                          side_effect=RuntimeError("Tcl unavailable")):
            RipperApp._check_crash_recovery(fake)


class TestSingleInstanceGuard(unittest.TestCase):
    class _Kernel:
        def __init__(self, last_error):
            self.last_error = last_error
            self.closed = []
            self.names = []

        def CreateMutexW(self, _security, _owned, name):
            self.names.append(name)
            return 123

        def GetLastError(self):
            return self.last_error

        def CloseHandle(self, handle):
            self.closed.append(handle)

    def test_bereits_existierender_mutex_blockiert_zweite_instanz(self):
        kernel = self._Kernel(ripper._ERROR_ALREADY_EXISTS)
        with patch.object(ripper.os, "name", "nt"):
            self.assertFalse(ripper._acquire_single_instance(kernel))
        self.assertEqual(kernel.closed, [123])

    def test_neuer_mutex_wird_bis_prozessende_gehalten(self):
        kernel = self._Kernel(0)
        with patch.object(ripper.os, "name", "nt"), \
             patch.object(ripper, "_INSTANCE_MUTEX", None):
            self.assertTrue(ripper._acquire_single_instance(kernel))
            self.assertEqual(ripper._INSTANCE_MUTEX, 123)

    def test_mutex_ist_global_aber_pro_benutzer_getrennt(self):
        first = ripper._build_instance_mutex_name("S-1-5-21-user-a")
        same = ripper._build_instance_mutex_name("S-1-5-21-user-a")
        other = ripper._build_instance_mutex_name("S-1-5-21-user-b")
        self.assertTrue(first.startswith("Global\\"))
        self.assertEqual(first, same)
        self.assertNotEqual(first, other)


class TestJournalOwnerIdentity(unittest.TestCase):
    def test_pid_und_starttoken_muessen_uebereinstimmen(self):
        journal = {"owner_pid": 42, "owner_process_start": "win:123"}
        self.assertTrue(recovery.journal_owner_state(
            journal, lambda _pid: (True, "win:123")))
        # Derselbe PID mit anderer Startzeit ist ein wiederverwendeter PID.
        self.assertFalse(recovery.journal_owner_state(
            journal, lambda _pid: (True, "win:999")))

    def test_toter_owner_ist_beweisbar_verwaist(self):
        journal = {"owner_pid": 42, "owner_process_start": "win:123"}
        self.assertFalse(recovery.journal_owner_state(
            journal, lambda _pid: (False, None)))

    def test_legacy_oder_api_fehler_bleibt_fail_closed_unbekannt(self):
        self.assertIsNone(recovery.journal_owner_state({"owner_pid": 42}))
        journal = {"owner_pid": 42, "owner_process_start": "win:123"}
        self.assertIsNone(recovery.journal_owner_state(
            journal, lambda _pid: (None, None)))
        self.assertIsNone(recovery.journal_owner_state(
            journal, lambda _pid: (_ for _ in ()).throw(OSError("denied"))))

    def test_current_token_wird_nur_fuer_beweisbar_lebenden_prozess_geliefert(self):
        with patch.object(recovery, "_query_process_identity",
                          return_value=(True, "win:777")):
            self.assertEqual(recovery.current_process_start_token(), "win:777")
        with patch.object(recovery, "_query_process_identity",
                          return_value=(None, None)):
            self.assertIsNone(recovery.current_process_start_token())


if __name__ == "__main__":
    unittest.main(verbosity=2)
