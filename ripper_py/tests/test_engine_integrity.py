"""Regressionstests für den atomaren, datenintegren Rip-Abschluss."""
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from ripper_py.core import engine as engine_mod
from ripper_py.core.engine import RipEngine, RipJob, _pick_tracks


class _FakeEngine(RipEngine):
    def __init__(self, *, tracks=None, remux_result=None, source_bytes=None):
        self.events = []
        super().__init__(
            makemkv="makemkv", mkvmerge="mkvmerge", mkvpropedit="missing",
            on_progress=lambda progress: None,
            on_done=lambda ok, err, path: self.events.append((ok, err, path)),
            on_log=lambda message, color=None: None)
        self._tracks = tracks or ([0], [(1, "ger")], [])
        self._remux_result = remux_result
        self._source_bytes = (source_bytes if source_bytes is not None
                              else b"\x1a\x45\xdf\xa3payload")

    def _do_makemkv_rip(self, job, tmp_dir, progress, start_time):
        source = tmp_dir / "source.mkv"
        source.write_bytes(self._source_bytes)
        return True, source, ""

    def _identify(self, mkv):
        return self._tracks

    def _scan_integrity(self, mkv):
        return True, []

    def _do_mkvmerge(self, tmp_mkv, final_path, vid_ids, sel_audio,
                     sel_subs, progress, start_time):
        final_path.write_bytes(b"\x1a\x45\xdf\xa3partial-remux")
        return self._remux_result or (True, "")


def _job(output):
    job = RipJob()
    job.output_path = Path(output)
    if job.output_expected_state == "file":
        job.confirm_output_overwrite()
    job.audio_sids = [1]
    job.audio_indices = [0]
    return job


class TestAtomicRipCommit(unittest.TestCase):
    def _run(self, eng, job, *, backup=True, write=True, journal=True,
             existing_progress=None, progress_state=None,
             owner_token="test-process-start"):
        if progress_state is None:
            progress_state = ((True, True, existing_progress)
                              if existing_progress is not None
                              else (False, False, {}))
        with patch.object(engine_mod, "backup_settings", return_value=backup), \
             patch.object(engine_mod, "write_settings", return_value=write), \
             patch.object(engine_mod, "restore_settings", return_value=True), \
             patch.object(engine_mod, "load_progress_state",
                          return_value=progress_state), \
             patch.object(engine_mod, "current_process_start_token",
                          return_value=owner_token), \
             patch.object(engine_mod, "save_progress", return_value=journal), \
             patch.object(engine_mod, "clear_progress") as clear_progress, \
             patch.object(engine_mod, "append_history"), \
             patch.object(engine_mod, "check_disk_space", return_value=(True, 10**12)):
            eng._run(job)
        return clear_progress

    def test_erfolg_ersetzt_ziel_erst_am_ende(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            target.write_bytes(b"vorherige-gute-datei")
            eng = _FakeEngine()

            self._run(eng, _job(target))

            self.assertEqual(target.read_bytes(), b"\x1a\x45\xdf\xa3payload")
            self.assertTrue(eng.events[-1][0])
            self.assertFalse(list(Path(td).glob("*.partial.mkv")))
            backups = list(Path(td).glob("*.ultra-original-*.mkv"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(),
                             b"vorherige-gute-datei")

    def test_remux_fehler_bewahrt_vorhandenes_ziel(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            old = b"vorherige-gute-datei"
            target.write_bytes(old)
            tracks = ([0], [(1, "ger"), (2, "eng")], [])
            eng = _FakeEngine(tracks=tracks, remux_result=(False, "Exit 2"))

            self._run(eng, _job(target))

            self.assertEqual(target.read_bytes(), old)
            self.assertFalse(eng.events[-1][0])
            self.assertIn("Exit 2", eng.events[-1][1])
            self.assertFalse(list(Path(td).glob(".*.partial.mkv")))

    def test_ungueltige_mkv_wird_nicht_committed(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            old = b"vorherige-gute-datei"
            target.write_bytes(old)
            eng = _FakeEngine(source_bytes=b"keine-matroska")

            self._run(eng, _job(target))

            self.assertEqual(target.read_bytes(), old)
            self.assertFalse(eng.events[-1][0])
            self.assertIn("EBML", eng.events[-1][1])

    def test_ohne_settings_backup_startet_der_rip_nicht(self):
        with tempfile.TemporaryDirectory() as td:
            eng = _FakeEngine()
            self._run(eng, _job(Path(td) / "episode.mkv"), backup=False)
            self.assertFalse(eng.events[-1][0])
            self.assertIn("gesichert", eng.events[-1][1])

    def test_ohne_bestaetigtes_recovery_journal_startet_makemkv_nicht(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            eng._do_makemkv_rip = unittest.mock.Mock()

            clear_progress = self._run(
                eng, _job(target), journal=False)

            eng._do_makemkv_rip.assert_not_called()
            clear_progress.assert_not_called()
            self.assertFalse(eng.events[-1][0])
            self.assertIn("Recovery-Journal", eng.events[-1][1])

    def test_ungueltiges_vorhandenes_journal_blockiert_neuen_rip(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            eng._do_makemkv_rip = unittest.mock.Mock()

            self._run(eng, _job(target),
                      progress_state=(True, False, {}))

            eng._do_makemkv_rip.assert_not_called()
            self.assertFalse(eng.events[-1][0])
            self.assertIn("ungueltig", eng.events[-1][1])

    def test_ohne_prozess_starttoken_wird_vor_settings_abgebrochen(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            eng._do_makemkv_rip = unittest.mock.Mock()

            self._run(eng, _job(target), owner_token=None)

            eng._do_makemkv_rip.assert_not_called()
            self.assertFalse(eng.events[-1][0])
            self.assertIn("Startidentitaet", eng.events[-1][1])

    def test_partial_liegt_neben_ziel_und_ist_eindeutig(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            with (patch.object(engine_mod.os, "getpid", return_value=820),
                  patch.object(engine_mod.threading, "get_ident",
                               return_value=2288),
                  patch.object(engine_mod.time, "time_ns",
                               return_value=1785001034060525000),
                  patch.object(engine_mod.secrets, "token_hex",
                               side_effect=("a" * 32, "b" * 32))):
                a = RipEngine._new_partial_path(target)
                b = RipEngine._new_partial_path(target)
            self.assertEqual(a.parent, target.parent)
            self.assertNotEqual(a, b)
            self.assertTrue(a.name.endswith(".partial.mkv"))

    def test_partial_tokenfehler_bricht_fail_closed_ab(self):
        with patch.object(
                engine_mod.secrets, "token_hex",
                side_effect=RuntimeError("kein sicherer Zufall")):
            self.assertEqual(
                RipEngine._new_partial_path(Path("episode.mkv")), Path())

    def test_cleanup_loescht_nur_eigenen_job(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "_tmp_rip"
            own = root / "job-eigen"
            other = root / "job-fremd"
            own.mkdir(parents=True)
            other.mkdir()
            (own / "a.mkv").write_bytes(b"x")
            (other / "b.mkv").write_bytes(b"y")
            eng = _FakeEngine()

            self.assertTrue(eng._cleanup(own, None))

            self.assertFalse(own.exists())
            self.assertTrue((other / "b.mkv").exists())

    def test_finalisierungsfehler_bewahrt_gepruefte_partialdatei(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            real_rename = engine_mod.os.rename

            def _locked_target(source, destination):
                if Path(destination) == target:
                    raise PermissionError("Ziel ist gesperrt")
                return real_rename(source, destination)

            with patch.object(engine_mod.os, "rename",
                              side_effect=_locked_target):
                self._run(eng, _job(target))

            self.assertFalse(target.exists())
            self.assertFalse(eng.events[-1][0])
            recovery = Path(eng.events[-1][2])
            self.assertTrue(recovery.is_file())
            self.assertEqual(recovery.read_bytes(), b"\x1a\x45\xdf\xa3payload")
            self.assertIn("blieb erhalten", eng.events[-1][1])

    def test_unvollstaendiger_vollscan_wird_nicht_committed_oder_geloescht(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            old = b"vorherige-gute-datei"
            target.write_bytes(old)
            eng = _FakeEngine()
            eng._scan_integrity = lambda _path: (
                False, ["File ended prematurely"])

            self._run(eng, _job(target))

            self.assertEqual(target.read_bytes(), old)
            self.assertFalse(eng.events[-1][0])
            recovery = Path(eng.events[-1][2])
            self.assertTrue(recovery.is_file())
            self.assertIn("prematurely", eng.events[-1][1])

    def test_spaete_datei_waehrend_validierung_wird_nicht_ueberschrieben(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            job = _job(target)  # Ziel ist beim Jobbau nachweislich frei.
            original_validate = eng._validate_output

            def _validate_then_late_write(*args, **kwargs):
                result = original_validate(*args, **kwargs)
                target.write_bytes(b"fremde-spaete-datei")
                return result

            eng._validate_output = _validate_then_late_write
            self._run(eng, job)

            self.assertEqual(target.read_bytes(), b"fremde-spaete-datei")
            self.assertFalse(eng.events[-1][0])
            recovery = Path(eng.events[-1][2])
            self.assertTrue(recovery.is_file())
            self.assertEqual(recovery.read_bytes(), b"\x1a\x45\xdf\xa3payload")

    def test_spaete_datei_im_atomaren_commit_gewinnt_no_clobber(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            job = _job(target)
            real_rename = engine_mod.os.rename

            def _late_rename(source, destination):
                if Path(destination) == target:
                    Path(destination).write_bytes(b"commit-race-datei")
                return real_rename(source, destination)

            with patch.object(engine_mod.os, "rename", side_effect=_late_rename):
                self._run(eng, job)

            self.assertEqual(target.read_bytes(), b"commit-race-datei")
            self.assertFalse(eng.events[-1][0])
            recovery = Path(eng.events[-1][2])
            self.assertTrue(recovery.is_file())
            self.assertEqual(recovery.read_bytes(), b"\x1a\x45\xdf\xa3payload")

    def test_geaendertes_bestaetigtes_ziel_wird_nicht_ersetzt(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            target.write_bytes(b"urspruenglich-bestaetigt")
            job = _job(target)
            eng = _FakeEngine()
            original_validate = eng._validate_output

            def _validate_then_swap(*args, **kwargs):
                result = original_validate(*args, **kwargs)
                replacement = Path(td) / "late.tmp"
                replacement.write_bytes(b"neue-fremde-datei")
                engine_mod.os.replace(str(replacement), str(target))
                return result

            eng._validate_output = _validate_then_swap
            self._run(eng, job)

            self.assertEqual(target.read_bytes(), b"neue-fremde-datei")
            self.assertFalse(eng.events[-1][0])
            self.assertTrue(Path(eng.events[-1][2]).is_file())

    def test_zieltausch_exakt_beim_claim_wird_erkannt_und_restauriert(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "episode.mkv"
            target.write_bytes(b"urspruenglich-bestaetigt")
            job = _job(target)
            eng = _FakeEngine()
            real_rename = engine_mod.os.rename
            raced = False

            def _rename_after_swap(source, destination):
                nonlocal raced
                if not raced and Path(source) == target:
                    raced = True
                    replacement = root / "claim-race.tmp"
                    replacement.write_bytes(b"fremde-claim-race-datei")
                    engine_mod.os.replace(str(replacement), str(target))
                return real_rename(source, destination)

            with patch.object(engine_mod.os, "rename", side_effect=_rename_after_swap):
                self._run(eng, job)

            self.assertTrue(raced)
            self.assertEqual(target.read_bytes(), b"fremde-claim-race-datei")
            self.assertFalse(eng.events[-1][0])
            self.assertTrue(Path(eng.events[-1][2]).is_file())
            self.assertFalse(list(root.glob("*.ultra-original-*.mkv")))

    def test_late_write_nach_claim_bewahrt_alt_neu_und_partial(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "episode.mkv"
            target.write_bytes(b"urspruenglich-bestaetigt")
            job = _job(target)
            eng = _FakeEngine()
            real_rename = engine_mod.os.rename
            raced = False

            def _rename_after_claim(source, destination):
                nonlocal raced
                if not raced and Path(destination) == target:
                    raced = True
                    target.write_bytes(b"fremde-datei-nach-claim")
                return real_rename(source, destination)

            with patch.object(engine_mod.os, "rename",
                              side_effect=_rename_after_claim):
                self._run(eng, job)

            self.assertTrue(raced)
            self.assertEqual(target.read_bytes(), b"fremde-datei-nach-claim")
            self.assertFalse(eng.events[-1][0])
            self.assertEqual(Path(eng.events[-1][2]).read_bytes(),
                             b"\x1a\x45\xdf\xa3payload")
            backups = list(root.glob("*.ultra-original-*.mkv"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), b"urspruenglich-bestaetigt")

    def test_altes_ziel_wird_nie_automatisch_geloescht(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "episode.mkv"
            target.write_bytes(b"urspruenglich-bestaetigt")
            eng = _FakeEngine()
            real_unlink = Path.unlink
            attempted = False

            def _watch_unlink(path, *args, **kwargs):
                nonlocal attempted
                if ".ultra-original-" in Path(path).name:
                    attempted = True
                return real_unlink(path, *args, **kwargs)

            with patch.object(Path, "unlink", autospec=True,
                              side_effect=_watch_unlink):
                self._run(eng, _job(target))

            self.assertFalse(attempted)
            self.assertTrue(eng.events[-1][0])
            self.assertEqual(target.read_bytes(), b"\x1a\x45\xdf\xa3payload")
            backups = list(root.glob("*.ultra-original-*.mkv"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(),
                             b"urspruenglich-bestaetigt")

    def test_freies_ziel_wird_erfolgreich_no_clobber_publiziert(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()

            self._run(eng, _job(target))

            self.assertTrue(eng.events[-1][0])
            self.assertEqual(target.read_bytes(), b"\x1a\x45\xdf\xa3payload")

    def test_windows_no_clobber_braucht_keine_hardlinks(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            with patch.object(engine_mod.os, "name", "nt"), \
                 patch.object(engine_mod.os, "link",
                              side_effect=OSError("hardlinks unsupported")) as link:
                self._run(eng, _job(target))
            self.assertGreaterEqual(link.call_count, 1)
            self.assertTrue(eng.events[-1][0])
            self.assertEqual(target.read_bytes(), b"\x1a\x45\xdf\xa3payload")

    def test_ungeloestes_recovery_journal_blockiert_naechsten_job(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            eng = _FakeEngine()
            self._run(
                eng, _job(target),
                existing_progress={"partial_output": "older.partial.mkv"})
            self.assertFalse(target.exists())
            self.assertFalse(eng.events[-1][0])
            self.assertIn("Crash-Recovery", eng.events[-1][1])

    def test_vorhandenes_ziel_ohne_explizite_bestaetigung_wird_abgelehnt(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            target.write_bytes(b"bestehend")
            job = RipJob()
            job.output_path = target
            eng = _FakeEngine()
            eng._do_makemkv_rip = unittest.mock.Mock()

            self._run(eng, job)

            self.assertEqual(target.read_bytes(), b"bestehend")
            self.assertFalse(eng.events[-1][0])
            self.assertIn("nicht explizit", eng.events[-1][1])
            eng._do_makemkv_rip.assert_not_called()


class TestEngineRecovery(unittest.TestCase):
    def test_run_safe_bewahrt_partial_rawdaten_und_stoppt_prozess(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            job_dir = root / "_tmp_rip" / "job-crash"
            job_dir.mkdir(parents=True)
            raw = job_dir / "source.mkv"
            partial = root / ".episode.crash.partial.mkv"
            proc = object()
            eng = _FakeEngine()

            def _crash(self, _job):
                raw.write_bytes(b"recoverable raw")
                partial.write_bytes(b"recoverable partial")
                self._active_tmp_dir = job_dir
                self._active_partial_path = partial
                self._proc = proc
                raise RuntimeError("Callback-Crash nach Remux")

            eng._run = types.MethodType(_crash, eng)
            with patch.object(engine_mod, "_kill_tree") as kill_tree, \
                 patch.object(engine_mod, "restore_settings", return_value=True), \
                 patch.object(engine_mod, "clear_progress") as clear_progress, \
                 patch("ripper_py.core.config.log_error"):
                eng._run_safe(RipJob())

            self.assertTrue(partial.is_file())
            self.assertTrue(raw.is_file())
            self.assertTrue(job_dir.is_dir())
            kill_tree.assert_called_once_with(proc)
            clear_progress.assert_not_called()
            self.assertIsNone(eng._proc)
            self.assertEqual(len(eng.events), 1)
            self.assertFalse(eng.events[0][0])
            self.assertEqual(Path(eng.events[0][2]), partial)

    def test_run_safe_gibt_rohdatei_als_recovery_aus(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            job_dir = root / "_tmp_rip" / "job-raw-crash"
            job_dir.mkdir(parents=True)
            raw = job_dir / "source.mkv"
            eng = _FakeEngine()

            def _crash(self, _job):
                raw.write_bytes(b"recoverable raw only")
                self._active_tmp_dir = job_dir
                self._active_partial_path = root / ".noch-nicht-erstellt.partial.mkv"
                raise RuntimeError("Crash vor Partial")

            eng._run = types.MethodType(_crash, eng)
            with patch.object(engine_mod, "restore_settings", return_value=True), \
                 patch.object(engine_mod, "clear_progress") as clear_progress, \
                 patch("ripper_py.core.config.log_error"):
                eng._run_safe(RipJob())

            self.assertTrue(raw.is_file())
            clear_progress.assert_not_called()
            self.assertEqual(Path(eng.events[0][2]), raw)

    def test_cleanup_fehler_belaesst_journal_und_aktiven_job(self):
        with tempfile.TemporaryDirectory() as td:
            job_dir = Path(td) / "_tmp_rip" / "job-gesperrt"
            job_dir.mkdir(parents=True)
            (job_dir / "source.mkv").write_bytes(b"raw")
            eng = _FakeEngine()
            eng._active_tmp_dir = job_dir

            with patch.object(engine_mod.shutil, "rmtree", return_value=None), \
                 patch.object(engine_mod, "restore_settings", return_value=True), \
                 patch.object(engine_mod, "clear_progress") as clear_progress:
                ok = eng._finalize_workspace(job_dir)

            self.assertFalse(ok)
            self.assertTrue(job_dir.is_dir())
            self.assertEqual(eng._active_tmp_dir, job_dir)
            clear_progress.assert_not_called()

    def test_restore_fehler_belaesst_journal_trotz_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            job_dir = Path(td) / "_tmp_rip" / "job-restore"
            job_dir.mkdir(parents=True)
            eng = _FakeEngine()
            eng._active_tmp_dir = job_dir

            with patch.object(engine_mod, "restore_settings", return_value=False), \
                 patch.object(engine_mod, "clear_progress") as clear_progress:
                ok = eng._finalize_workspace(job_dir)

            self.assertFalse(ok)
            self.assertFalse(job_dir.exists())
            clear_progress.assert_not_called()


class TestEngineSerialisierung(unittest.TestCase):
    def test_stop_und_sofortiger_neustart_ueberlappt_nicht(self):
        entered = threading.Event()
        release = threading.Event()
        callbacks = []
        concurrent = 0
        maximum = 0
        counter_lock = threading.Lock()

        class _BlockingEngine(RipEngine):
            def _run(self, job):
                nonlocal concurrent, maximum
                with counter_lock:
                    concurrent += 1
                    maximum = max(maximum, concurrent)
                entered.set()
                release.wait(2)
                with counter_lock:
                    concurrent -= 1
                self._finish(False, "Abgebrochen", Path())

        eng = _BlockingEngine(
            "makemkv", "mkvmerge", "mkvpropedit",
            lambda progress: None,
            lambda ok, err, path: callbacks.append((ok, err, path)),
            lambda message, color=None: None)
        job = RipJob()

        self.assertTrue(eng.start(job))
        self.assertTrue(entered.wait(1))
        eng.stop()
        self.assertFalse(eng.start(job))
        release.set()
        eng._thread.join(2)

        self.assertEqual(maximum, 1)
        self.assertEqual(len(callbacks), 1)
        self.assertFalse(eng.is_running())

    def test_abbruchpfad_meldet_on_done_genau_einmal(self):
        class _CancelEngine(_FakeEngine):
            def _do_makemkv_rip(self, job, tmp_dir, progress, start_time):
                self._cancel = True
                return False, None, "Abgebrochen"

        with tempfile.TemporaryDirectory() as td:
            eng = _CancelEngine()
            TestAtomicRipCommit()._run(eng, _job(Path(td) / "episode.mkv"))

        self.assertEqual(len(eng.events), 1)
        self.assertFalse(eng.events[0][0])
        self.assertIn("Abgebrochen", eng.events[0][1])


class TestTrackSelectionGuards(unittest.TestCase):
    def test_malformed_inputs_throw_never(self):
        samples = [None, 42, "text", {"x": 1}, [object()], [(True, None)]]
        for tracks in samples:
            with self.subTest(tracks=repr(tracks)):
                self.assertIsInstance(_pick_tracks(tracks, object(), object()), list)

    def test_duplicate_indices_are_not_treated_as_exact_selection(self):
        tracks = [(1, "ger"), (2, "eng")]
        self.assertEqual(_pick_tracks(tracks, [], [0, 0]), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
