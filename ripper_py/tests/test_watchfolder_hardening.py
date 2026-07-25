import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ripper_py.core import watchfolder as wf


def _make_bdmv(source: Path, *, direct=False):
    bdmv = source if direct else source / "BDMV"
    (bdmv / "STREAM").mkdir(parents=True)
    (bdmv / "index.bdmv").write_bytes(b"INDX")
    (bdmv / "STREAM" / "00001.m2ts").write_bytes(b"video-data")
    return bdmv


class WatchFolderFingerprintTests(unittest.TestCase):
    def test_enclosing_disc_root_and_direct_bdmv_are_both_supported(self):
        with tempfile.TemporaryDirectory() as td:
            watch = Path(td) / "watch"
            disc = watch / "Disc One"
            bdmv = _make_bdmv(disc)

            from_watch = wf.scan_folder(watch)
            self.assertEqual(len(from_watch), 1)
            self.assertEqual(Path(from_watch[0]["path"]), disc)
            self.assertEqual(Path(from_watch[0]["bdmv_path"]), bdmv)
            self.assertEqual(from_watch[0]["file_count"], 2)

            from_disc = wf.scan_folder(disc)
            self.assertEqual(Path(from_disc[0]["path"]), disc)

            from_direct = wf.scan_folder(bdmv)
            self.assertEqual(Path(from_direct[0]["path"]), bdmv)
            self.assertEqual(from_direct[0]["kind"], "bdmv")

    def test_every_stability_dimension_resets_the_timer(self):
        base = {
            "size": 100, "mtime_ns": 10, "file_id": "1:2",
            "file_count": 3, "newest_mtime_ns": 11, "tree_id": "abc",
        }
        stable, previous = wf.is_stable(None, base, 100.0, 30)
        self.assertFalse(stable)
        self.assertTrue(wf.is_stable(previous, base, 131.0, 30)[0])

        for field, changed in (
                ("mtime_ns", 12), ("file_id", "1:9"), ("file_count", 4),
                ("newest_mtime_ns", 99), ("tree_id", "different")):
            candidate = dict(base)
            candidate[field] = changed
            is_ready, reset = wf.is_stable(previous, candidate, 131.0, 30)
            self.assertFalse(is_ready, field)
            self.assertEqual(reset["first_seen"], 131.0, field)

    def test_bdmv_metadata_fingerprint_changes_without_size_change(self):
        with tempfile.TemporaryDirectory() as td:
            disc = Path(td) / "Disc"
            bdmv = _make_bdmv(disc)
            first = wf.scan_folder(disc)[0]
            stream = bdmv / "STREAM" / "00001.m2ts"
            old = stream.stat()
            # Same byte count, but a new mtime must invalidate stability.
            stream.write_bytes(b"other-data")
            os.utime(stream, ns=(old.st_atime_ns, old.st_mtime_ns + 1_000_000))
            second = wf.scan_folder(disc)[0]
            self.assertEqual(first["size"], second["size"])
            self.assertNotEqual(first["signature"], second["signature"])
            self.assertNotEqual(first["tree_id"], second["tree_id"])

    def test_same_size_same_mtime_file_replacement_uses_file_id(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            iso = root / "disc.iso"
            iso.write_bytes(b"12345678")
            first = wf.scan_folder(root)[0]
            original = iso.stat()

            replacement = root / "replacement.tmp"
            replacement.write_bytes(b"abcdefgh")
            os.utime(replacement,
                     ns=(original.st_atime_ns, original.st_mtime_ns))
            os.replace(replacement, iso)
            second = wf.scan_folder(root)[0]

            self.assertEqual(first["size"], second["size"])
            self.assertEqual(first["mtime_ns"], second["mtime_ns"])
            self.assertNotEqual(first["file_id"], second["file_id"])
            self.assertNotEqual(first["signature"], second["signature"])


class WatchFolderPersistentStateTests(unittest.TestCase):
    def test_state_machine_survives_restart_and_completed_is_not_requeued(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "watch"
            root.mkdir()
            iso = root / "disc.iso"
            iso.write_bytes(b"x" * 2048)
            state_file = Path(td) / "watch_state.json"

            ready, state = wf.scan_persistent(
                root, now=100.0, min_stable_s=30, state_file=state_file)
            self.assertEqual(ready, [])
            self.assertTrue(state_file.is_file())

            ready, state = wf.scan_persistent(
                root, now=131.0, min_stable_s=30, state_file=state_file)
            self.assertEqual(len(ready), 1)
            source = ready[0]
            sig = source["signature"]
            self.assertEqual(state["sources"][sig]["status"], "stable")

            state, saved = wf.transition_persistent(
                source, "queued", now=132.0, state_file=state_file)
            self.assertTrue(saved)
            self.assertEqual(state["sources"][sig]["status"], "queued")
            self.assertEqual(state["sources"][sig]["attempts"], 1)

            state, saved = wf.transition_persistent(
                sig, "completed", now=140.0, state_file=state_file)
            self.assertTrue(saved)
            self.assertEqual(state["sources"][sig]["status"], "completed")

            # Simulate a new process: state is loaded exclusively from disk.
            ready, reloaded = wf.scan_persistent(
                root, now=300.0, min_stable_s=30, state_file=state_file)
            self.assertEqual(ready, [])
            self.assertEqual(reloaded["sources"][sig]["status"], "completed")

    def test_failed_can_be_explicitly_retried_but_completed_is_terminal(self):
        candidate = {
            "path": "X:/disc.iso", "kind": "iso", "size": 1,
            "mtime_ns": 2, "file_id": "3:4", "file_count": 1,
            "newest_mtime_ns": 2, "tree_id": "",
        }
        candidate["signature"] = wf.source_signature(candidate)
        state = wf.empty_state()
        state["sources"][candidate["signature"]] = wf._source_record(
            candidate, "stable", 1.0)

        # stable -> completed is forbidden; queue acknowledgement is required.
        self.assertEqual(wf.mark_completed(state, candidate), state)
        queued = wf.mark_queued(state, candidate, now=2.0)
        failed = wf.mark_failed(queued, candidate, "Lesefehler", now=3.0)
        self.assertEqual(
            failed["sources"][candidate["signature"]]["status"], "failed")
        self.assertEqual(
            failed["sources"][candidate["signature"]]["error"], "Lesefehler")
        retried = wf.mark_queued(failed, candidate, now=4.0)
        completed = wf.mark_completed(retried, candidate, now=5.0)
        self.assertEqual(
            completed["sources"][candidate["signature"]]["status"],
            "completed")
        self.assertEqual(wf.mark_failed(completed, candidate, "late"), completed)

    def test_corrupt_persistent_state_fails_closed_and_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "watch"
            root.mkdir()
            (root / "disc.iso").write_bytes(b"iso")
            state_file = Path(td) / "watch_state.json"
            corrupt = "{not valid json"
            state_file.write_text(corrupt, encoding="utf-8")

            ready, state = wf.scan_persistent(
                root, now=100.0, min_stable_s=0, state_file=state_file)
            self.assertEqual(ready, [])
            self.assertEqual(state, wf.empty_state())
            self.assertEqual(state_file.read_text(encoding="utf-8"), corrupt)

    def test_saved_json_is_normalized_and_readable(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "watch_state.json"
            state = {"sizes": {"x.iso": {"size": 7, "first_seen": 10}},
                     "processed": ["x.iso|7", "x.iso|7"]}
            self.assertTrue(wf.save_state(state, target))
            raw = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(raw["version"], wf.STATE_VERSION)
            self.assertEqual(raw["processed"], ["x.iso|7"])
            self.assertEqual(wf.load_state(target), wf.normalize_state(state))

    def test_queue_requires_provable_owner_identity(self):
        candidate = {
            "path": "X:/disc.iso", "kind": "iso", "size": 1,
            "mtime_ns": 2, "file_id": "3:4", "file_count": 1,
            "newest_mtime_ns": 2, "tree_id": "",
        }
        candidate["signature"] = wf.source_signature(candidate)
        state = wf.empty_state()
        state["sources"][candidate["signature"]] = wf._source_record(
            candidate, "stable", 1.0)
        with patch.object(wf, "current_process_start_token",
                          return_value=None):
            self.assertEqual(wf.mark_queued(state, candidate), state)

    def test_only_proven_orphan_is_released_for_retry(self):
        candidate = {
            "path": "X:/disc.iso", "kind": "iso", "size": 1,
            "mtime_ns": 2, "file_id": "3:4", "file_count": 1,
            "newest_mtime_ns": 2, "tree_id": "",
        }
        candidate["signature"] = wf.source_signature(candidate)
        state = wf.empty_state()
        state["sources"][candidate["signature"]] = wf._source_record(
            candidate, "stable", 1.0)
        queued = wf.mark_queued(
            state, candidate, now=2.0, owner_pid=42,
            owner_process_start="win:123")

        live = wf.reconcile_queued(
            queued, query=lambda _pid: (True, "win:123"), now=3.0)
        unknown = wf.reconcile_queued(
            queued, query=lambda _pid: (None, None), now=3.0)
        orphan = wf.reconcile_queued(
            queued, query=lambda _pid: (False, None), now=3.0)

        sig = candidate["signature"]
        self.assertEqual(live["sources"][sig]["status"], "queued")
        self.assertEqual(unknown["sources"][sig]["status"], "queued")
        self.assertEqual(orphan["sources"][sig]["status"], "retry")
        self.assertNotIn("owner_pid", orphan["sources"][sig])
        ready, _state = wf.scan_for_ready(
            "X:/does-not-exist", orphan, now=4.0, min_stable_s=0)
        self.assertEqual(ready, [])

    def test_persistent_startup_reoffers_proven_orphan(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "watch"
            root.mkdir()
            (root / "disc.iso").write_bytes(b"x" * 2048)
            state_file = Path(td) / "watch_state.json"
            wf.scan_persistent(root, now=100.0, min_stable_s=0,
                               state_file=state_file)
            ready, _state = wf.scan_persistent(
                root, now=101.0, min_stable_s=0, state_file=state_file)
            self.assertEqual(len(ready), 1)
            source = ready[0]
            _state, saved = wf.transition_persistent(
                source, "queued", now=102.0, state_file=state_file,
                owner_pid=42, owner_process_start="win:123")
            self.assertTrue(saved)

            with patch.object(wf, "journal_owner_state", return_value=False):
                ready, state = wf.scan_persistent(
                    root, now=103.0, min_stable_s=0,
                    state_file=state_file)
            self.assertEqual(len(ready), 1)
            sig = source["signature"]
            self.assertEqual(state["sources"][sig]["status"], "retry")
            self.assertEqual(ready[0]["watch_status"], "retry")

    def test_uncertain_queue_release_never_touches_foreign_live_owner(self):
        candidate = {
            "path": "X:/disc.iso", "kind": "iso", "size": 1,
            "mtime_ns": 2, "file_id": "3:4", "file_count": 1,
            "newest_mtime_ns": 2, "tree_id": "",
        }
        candidate["signature"] = wf.source_signature(candidate)
        state = wf.empty_state()
        state["sources"][candidate["signature"]] = wf._source_record(
            candidate, "stable", 1.0)
        queued = wf.mark_queued(
            state, candidate, owner_pid=4242,
            owner_process_start="win:foreign")
        with tempfile.TemporaryDirectory() as td:
            state_file = Path(td) / "watch.json"
            self.assertTrue(wf.save_state(queued, state_file))
            with patch.object(wf, "journal_owner_state", return_value=True), \
                 patch.object(wf, "current_process_start_token",
                              return_value="win:current"):
                unchanged, released = wf.release_queue_persistent(
                    candidate, state_file=state_file)
        self.assertFalse(released)
        self.assertEqual(
            unchanged["sources"][candidate["signature"]]["status"],
            "queued")

    def test_own_uncertain_queue_is_confirmed_as_retry(self):
        candidate = {
            "path": "X:/disc.iso", "kind": "iso", "size": 1,
            "mtime_ns": 2, "file_id": "3:4", "file_count": 1,
            "newest_mtime_ns": 2, "tree_id": "",
        }
        candidate["signature"] = wf.source_signature(candidate)
        state = wf.empty_state()
        state["sources"][candidate["signature"]] = wf._source_record(
            candidate, "stable", 1.0)
        queued = wf.mark_queued(
            state, candidate, owner_pid=os.getpid(),
            owner_process_start="win:current")
        with tempfile.TemporaryDirectory() as td:
            state_file = Path(td) / "watch.json"
            self.assertTrue(wf.save_state(queued, state_file))
            with patch.object(wf, "journal_owner_state", return_value=True), \
                 patch.object(wf, "current_process_start_token",
                              return_value="win:current"):
                released_state, released = wf.release_queue_persistent(
                    candidate, state_file=state_file)
        self.assertTrue(released)
        self.assertEqual(
            released_state["sources"][candidate["signature"]]["status"],
            "retry")

    def test_terminal_publish_mit_temporaerem_readback_fehler_ist_idempotent(self):
        candidate = {
            "path": "X:/disc.iso", "kind": "iso", "size": 1,
            "mtime_ns": 2, "file_id": "3:4", "file_count": 1,
            "newest_mtime_ns": 2, "tree_id": "",
        }
        candidate["signature"] = wf.source_signature(candidate)
        state = wf.empty_state()
        state["sources"][candidate["signature"]] = wf._source_record(
            candidate, "stable", 1.0)
        queued = wf.mark_queued(
            state, candidate, owner_pid=42,
            owner_process_start="win:123")
        with tempfile.TemporaryDirectory() as td:
            state_file = Path(td) / "watch.json"
            self.assertTrue(wf.save_state(queued, state_file))
            real_save = wf.save_state

            def _publish_but_report_false(value, path=None):
                self.assertTrue(real_save(value, path))
                return False

            with patch.object(wf, "save_state",
                              side_effect=_publish_but_report_false):
                completed, saved = wf.transition_persistent(
                    candidate, "completed", state_file=state_file)
            self.assertTrue(saved)
            self.assertEqual(completed["sources"][candidate["signature"]][
                "status"], "completed")
            # Ein weiterer Callback bestaetigt den bereits gelesenen
            # Terminalzustand, statt endlos pending zu bleiben.
            _same, saved_again = wf.transition_persistent(
                candidate, "completed", state_file=state_file)
            self.assertTrue(saved_again)

    def test_public_api_never_throws_on_malformed_values(self):
        class _Explodes:
            def __str__(self):
                raise RuntimeError("no str")

            def __bool__(self):
                raise RuntimeError("no bool")

        self.assertEqual(wf.classify_path(None), "other")
        self.assertEqual(wf.scan_folder(None), [])
        self.assertEqual(wf.source_signature(None), "")
        self.assertEqual(wf.signature(_Explodes(), _Explodes()), "|0")
        self.assertEqual(wf.scan_for_ready(None, "bad"),
                         ([], wf.empty_state()))
        self.assertFalse(wf.save_state(object(), object()))


if __name__ == "__main__":
    unittest.main()
