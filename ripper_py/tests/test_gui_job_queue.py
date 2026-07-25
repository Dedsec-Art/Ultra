"""GUI-freie Regressionstests für die Nachbearbeitungs-FIFO."""
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ripper_py.core import (addaudio, anilist, jellyfin, metadata, postprocess,
                            subtitles_dl, tmdb, transcode)
from ripper_py.gui import main_window
from ripper_py.gui.main_window import RipperApp


class TestPostProductionQueue(unittest.TestCase):
    def test_laufender_job_reiht_weitere_datei_ein(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "episode.mkv"
            src.write_bytes(b"x")
            logs = []
            fake = SimpleNamespace(
                _tc_running=True, _tc_queue=[],
                _log=lambda message, color=None: logs.append(message))

            RipperApp._start_transcode_job(
                fake, src, do_transcode=True, do_normalize=False)

            self.assertEqual(fake._tc_queue, [(src, True, False, False)])
            self.assertTrue(logs)

    def test_gleiche_datei_wird_zusammengefuehrt(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "episode.mkv"
            src.write_bytes(b"x")
            fake = SimpleNamespace(
                _tc_running=True, _tc_queue=[(src, True, False)],
                _log=lambda *args: None)

            RipperApp._start_transcode_job(
                fake, src, do_transcode=False, do_normalize=True)

            self.assertEqual(fake._tc_queue, [(src, True, True, False)])

    def test_naechster_job_startet_fifo_und_fehlende_quelle_faellt_weg(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            missing = root / "fehlt.mkv"
            present = root / "da.mkv"
            present.write_bytes(b"x")
            started = []
            fake = SimpleNamespace(
                _tc_running=False,
                _tc_queue=[(missing, True, False), (present, False, True)],
                _log=lambda *args: None,
                _start_transcode_job=lambda src, **opts:
                    started.append((src, opts)))

            RipperApp._start_next_transcode_job(fake)

            self.assertEqual(len(started), 1)
            self.assertEqual(started[0][0], present)
            self.assertEqual(started[0][1], {
                "do_transcode": False, "do_normalize": True,
                "finalize_rip": False})
            self.assertEqual(fake._tc_queue, [])

    def test_waehrend_encode_ersetzte_quelle_bleibt_unangetastet(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "episode.mkv"
            src.write_bytes(b"original")
            logs, processed, verified, hooks, notices = [], [], [], [], []
            done = threading.Event()

            def _transcode(_hb, _src, dst, **_kwargs):
                Path(_src).write_bytes(b"foreign source")
                Path(dst).write_bytes(b"compressed")
                return True, ""

            def _verify(path, **kwargs):
                verified.append(Path(path))
                callback = kwargs.get("after_stats")
                if callback:
                    callback()

            fake = SimpleNamespace(
                _tc_running=False, _tc_queue=[],
                _cfg={"TranscodeReplace": "1", "TranscodeCodec": "x265",
                      "TranscodeQuality": "22", "TranscodePreset": "medium",
                      "HandBrakePath": "hb"},
                _ffmpeg="ffmpeg", _progressbar=SimpleNamespace(set=lambda _v: None),
                after=lambda _delay, callback: callback(),
                _log=lambda message, color=None: logs.append((message, color)),
                _notify=lambda title, body: notices.append((title, body)),
                _src_is_hdr=lambda _path: False,
                _validate_postprod_output=lambda _path, _source=None: (True, ""),
                _postprocess_tracks=lambda path, after_pgs=None: (
                    processed.append(Path(path)),
                    after_pgs() if callable(after_pgs) else None),
                _verify_rip=_verify,
                _post_finish_extras=lambda path: hooks.append(Path(path)),
                _start_next_transcode_job=lambda: done.set())

            with patch.object(transcode, "find_handbrake", return_value="hb"), \
                 patch.object(transcode, "transcode_file",
                              side_effect=_transcode):
                RipperApp._start_transcode_job(
                    fake, src, do_transcode=True, do_normalize=False,
                    finalize_rip=True)
                self.assertTrue(done.wait(2))

            separate = root / "episode.tc.mkv"
            self.assertEqual(src.read_bytes(), b"foreign source")
            self.assertEqual(separate.read_bytes(), b"compressed")
            self.assertEqual(processed, [separate])
            self.assertEqual(verified, [separate])
            self.assertEqual(hooks, [separate])
            self.assertTrue(any("separate Datei" in message
                                for message, _color in logs))
            self.assertIn("Hinweisen", notices[-1][0])

    def test_vorhandene_fremde_tc_datei_wird_nie_ueberschrieben(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "episode.mkv"
            fixed = root / "episode.tc.mkv"
            src.write_bytes(b"original")
            fixed.write_bytes(b"foreign staging")
            processed = []
            done = threading.Event()

            def _transcode(_hb, _src, dst, **_kwargs):
                Path(dst).write_bytes(b"compressed")
                return True, ""

            fake = SimpleNamespace(
                _tc_running=False, _tc_queue=[],
                _cfg={"TranscodeReplace": "0", "HandBrakePath": "hb"},
                _ffmpeg="ffmpeg", _progressbar=SimpleNamespace(set=lambda _v: None),
                after=lambda _delay, callback: callback(),
                _log=lambda *_args: None, _notify=lambda *_args: None,
                _src_is_hdr=lambda _path: False,
                _validate_postprod_output=lambda _path, _source=None: (True, ""),
                _postprocess_tracks=lambda path, after_pgs=None: (
                    processed.append(Path(path)),
                    after_pgs() if callable(after_pgs) else None),
                _start_next_transcode_job=lambda: done.set())

            with patch.object(transcode, "find_handbrake", return_value="hb"), \
                 patch.object(transcode, "transcode_file",
                              side_effect=_transcode):
                RipperApp._start_transcode_job(
                    fake, src, do_transcode=True, do_normalize=False)
                self.assertTrue(done.wait(2))

            self.assertEqual(src.read_bytes(), b"original")
            self.assertEqual(fixed.read_bytes(), b"foreign staging")
            self.assertEqual(len(processed), 1)
            self.assertNotEqual(processed[0], fixed)
            self.assertEqual(processed[0].read_bytes(), b"compressed")
            self.assertTrue(processed[0].name.startswith("episode.tc-"))

    def test_austausch_vor_worker_start_verhindert_encoder_und_track_edits(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "episode.mkv"
            src.write_bytes(b"original")
            processed = []
            done = threading.Event()

            class _RacingThread:
                def __init__(self, target, **_kwargs):
                    self._target = target

                def start(self):
                    src.write_bytes(b"foreign before worker")
                    self._target()

            fake = SimpleNamespace(
                _tc_running=False, _tc_queue=[],
                _cfg={"TranscodeReplace": "1", "HandBrakePath": "hb"},
                _ffmpeg="ffmpeg", _progressbar=SimpleNamespace(set=lambda _v: None),
                after=lambda _delay, callback: callback(),
                _log=lambda *_args: None, _notify=lambda *_args: None,
                _src_is_hdr=lambda _path: False,
                _validate_postprod_output=lambda *_args: (True, ""),
                _postprocess_tracks=lambda path, after_pgs=None:
                    processed.append(Path(path)),
                _start_next_transcode_job=lambda: done.set())

            with patch.object(transcode, "find_handbrake", return_value="hb"), \
                 patch.object(transcode, "transcode_file") as encoder, \
                 patch.object(main_window.threading, "Thread", _RacingThread):
                RipperApp._start_transcode_job(
                    fake, src, do_transcode=True, do_normalize=False)

            self.assertTrue(done.is_set())
            encoder.assert_not_called()
            self.assertEqual(src.read_bytes(), b"foreign before worker")
            self.assertEqual(processed, [])

    def test_normalize_race_bewahrt_quelle_und_fremde_norm_datei(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "episode.mkv"
            fixed = root / "episode.norm.mkv"
            src.write_bytes(b"original")
            fixed.write_bytes(b"foreign norm staging")
            processed = []
            done = threading.Event()

            def _normalize(_ffmpeg, source, dst, **_kwargs):
                Path(source).write_bytes(b"foreign source")
                Path(dst).write_bytes(b"normalized")
                return True, ""

            fake = SimpleNamespace(
                _tc_running=False, _tc_queue=[], _cfg={}, _ffmpeg="ffmpeg",
                _progressbar=SimpleNamespace(set=lambda _v: None),
                after=lambda _delay, callback: callback(),
                _log=lambda *_args: None, _notify=lambda *_args: None,
                _validate_postprod_output=lambda _path, _source=None: (True, ""),
                _postprocess_tracks=lambda path, after_pgs=None: (
                    processed.append(Path(path)),
                    after_pgs() if callable(after_pgs) else None),
                _start_next_transcode_job=lambda: done.set())

            with patch.object(transcode, "normalize_file",
                              side_effect=_normalize):
                RipperApp._start_transcode_job(
                    fake, src, do_transcode=False, do_normalize=True)
                self.assertTrue(done.wait(2))

            self.assertEqual(src.read_bytes(), b"foreign source")
            self.assertEqual(fixed.read_bytes(), b"foreign norm staging")
            self.assertEqual(len(processed), 1)
            self.assertNotEqual(processed[0], fixed)
            self.assertTrue(processed[0].name.startswith("episode.norm-"))
            self.assertEqual(processed[0].read_bytes(), b"normalized")

    def test_ungeprueftes_ein_byte_transcode_ersetzt_original_nicht(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "episode.mkv"
            src.write_bytes(b"valuable original")
            logs = []
            done = threading.Event()

            def _transcode(_hb, _src, dst, **_kwargs):
                Path(dst).write_bytes(b"X")
                return True, ""

            fake = SimpleNamespace(
                _tc_running=False, _tc_queue=[],
                _cfg={"TranscodeReplace": "1", "HandBrakePath": "hb"},
                _ffmpeg="ffmpeg", _progressbar=SimpleNamespace(set=lambda _v: None),
                after=lambda _delay, callback: callback(),
                _log=lambda message, color=None: logs.append((message, color)),
                _notify=lambda *_args: None,
                _src_is_hdr=lambda _path: False,
                _validate_postprod_output=lambda _path, _source=None: (
                    False, "Dateiende nicht vollstaendig"),
                _postprocess_tracks=lambda _path, after_pgs=None: (
                    after_pgs() if callable(after_pgs) else None),
                _start_next_transcode_job=lambda: done.set())

            with patch.object(transcode, "find_handbrake", return_value="hb"), \
                 patch.object(transcode, "transcode_file",
                              side_effect=_transcode):
                RipperApp._start_transcode_job(
                    fake, src, do_transcode=True, do_normalize=False)
                self.assertTrue(done.wait(2))

            self.assertEqual(src.read_bytes(), b"valuable original")
            self.assertTrue(any(color == "DarkOrange" for _message, color in logs))
            self.assertFalse(any(color == "DarkGreen" and "komprimiert" in message
                                 for message, color in logs))


class TestAddAudioSafety(unittest.TestCase):
    class _ImmediateThread:
        def __init__(self, target, **_kwargs):
            self._target = target

        def start(self):
            self._target()

    @staticmethod
    def _fake(root, *, validation):
        logs, notices, validations = [], [], []
        tool = root / "mkvmerge.exe"
        ffmpeg = root / "ffmpeg.exe"
        tool.write_bytes(b"tool")
        ffmpeg.write_bytes(b"tool")

        def _validate(path, **kwargs):
            validations.append((Path(path), kwargs))
            return validation

        fake = SimpleNamespace(
            _aa_running=False, _mkvmerge=str(tool), _ffmpeg=str(ffmpeg),
            _ffprobe="", _progressbar=SimpleNamespace(set=lambda _value: None),
            after=lambda _delay, callback: callback(),
            _log=lambda message, color=None: logs.append((message, color)),
            _notify=lambda title, body: notices.append((title, body)),
            _validate_postprod_output=_validate)
        return fake, logs, notices, validations

    def test_unvollstaendige_addaudio_ausgabe_ersetzt_original_nicht(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "episode.mkv"
            external = root / "german.ac3"
            source.write_bytes(b"valuable original")
            external.write_bytes(b"external audio")
            fake, logs, notices, validations = self._fake(
                root, validation=(False, "Paketende defekt"))
            prepared = [{"file": str(external), "track_id": 4,
                         "lang": "ger", "name": "Deutsch"}]

            snapshot = root / ".snapshot.mkv"
            output = root / "episode.addaudio-unverified-race.mkv"
            snapshot.write_bytes(source.read_bytes())

            def _transaction(_mm, _source, additions, **kwargs):
                ready, error = kwargs["prepare"](snapshot, additions)
                self.assertTrue(ready, error)
                output.write_bytes(b"invalid merged output")
                valid, validation_error = kwargs["validator"](output, snapshot)
                self.assertFalse(valid)
                return (False, validation_error,
                        {"output_recovery": str(output),
                         "source_recovery": "", "final_path": str(output)})

            with patch.object(addaudio, "prepare_additions",
                              return_value=(prepared, "")), \
                 patch.object(addaudio, "add_audio_transaction",
                              side_effect=_transaction), \
                 patch.object(main_window.threading, "Thread",
                              self._ImmediateThread):
                RipperApp._start_add_audio(
                    fake, source, prepared, False, True, False)

            self.assertEqual(source.read_bytes(), b"valuable original")
            self.assertEqual(output.read_bytes(), b"invalid merged output")
            self.assertEqual(validations[0][1]["source_path"], snapshot)
            self.assertEqual(validations[0][1]["expected_audio_delta"], 1)
            self.assertFalse(notices)
            self.assertTrue(any("Sicher abgebrochen" in message
                                for message, _color in logs))
            self.assertFalse(any(color == "DarkGreen" for _message, color in logs))

    def test_replace_fehler_behaelt_gepruefte_addaudio_datei(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "episode.mkv"
            external = root / "german.ac3"
            source.write_bytes(b"valuable original")
            external.write_bytes(b"external audio")
            fake, logs, notices, _validations = self._fake(
                root, validation=(True, ""))
            prepared = [{"file": str(external), "track_id": 4,
                         "lang": "ger", "name": "Deutsch"}]

            snapshot = root / ".snapshot.mkv"
            output = root / "episode.addaudio-validated-recovery-race.mkv"
            snapshot.write_bytes(source.read_bytes())

            def _transaction(_mm, _source, additions, **kwargs):
                ready, error = kwargs["prepare"](snapshot, additions)
                self.assertTrue(ready, error)
                output.write_bytes(b"verified merged output")
                self.assertEqual(kwargs["validator"](output, snapshot), (True, ""))
                return (False, "Original gesperrt",
                        {"output_recovery": str(output),
                         "source_recovery": "", "final_path": str(output)})

            with patch.object(addaudio, "prepare_additions",
                              return_value=(prepared, "")), \
                 patch.object(addaudio, "add_audio_transaction",
                              side_effect=_transaction), \
                 patch.object(main_window.threading, "Thread",
                              self._ImmediateThread):
                RipperApp._start_add_audio(
                    fake, source, prepared, False, True, False)

            self.assertEqual(source.read_bytes(), b"valuable original")
            self.assertEqual(output.read_bytes(), b"verified merged output")
            self.assertTrue(any("Ausgabe bewahrt" in message
                                for message, _color in logs))
            self.assertFalse(notices)
            self.assertFalse(any(color == "DarkGreen" for _message, color in logs))


class TestPostFinishSequencing(unittest.TestCase):
    def test_untertitel_laufen_vor_jellyfin_refresh(self):
        events = []
        done = threading.Event()
        fake = SimpleNamespace(
            _cfg={}, _mkvmerge="mkvmerge",
            after=lambda _delay, callback: callback(),
            _log=lambda *_args: None)

        def _subs(*_args, **_kwargs):
            events.append("subtitles")
            return True, 1, "ok"

        def _refresh(*_args, **_kwargs):
            events.append("jellyfin")
            done.set()
            return True, "ok"

        with tempfile.TemporaryDirectory() as td, \
             patch.object(subtitles_dl, "download_after_rip",
                          side_effect=_subs), \
             patch.object(jellyfin, "refresh_after_rip",
                          side_effect=_refresh):
            RipperApp._post_finish_extras(fake, Path(td) / "episode.mkv")
            self.assertTrue(done.wait(2))

        self.assertEqual(events, ["subtitles", "jellyfin"])

    def test_stats_der_finalen_transcode_datei_laufen_vor_hook(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "episode.mkv"
            path.write_bytes(b"mkv")
            events = []
            done = threading.Event()
            fake = SimpleNamespace(
                _cfg={"AutoTranscode": "1", "DeepVerify": "0"},
                _engine=SimpleNamespace(write_stats_tags=True),
                _stats_busy=set(), _mkvpropedit="mkvpropedit",
                after=lambda _delay, callback: callback(),
                _log=lambda *_args: None)

            def _stats(*_args, **_kwargs):
                events.append("stats")
                return True, ""

            with patch.object(metadata, "add_stats_tags", side_effect=_stats):
                RipperApp._post_rip_stats_async(
                    fake, path,
                    after_write=lambda: (events.append("hook"), done.set()),
                    postprod_complete=True)
                self.assertTrue(done.wait(2))

            self.assertEqual(events, ["stats", "hook"])

    def test_in_metadaten_transaktion_geschriebene_stats_laufen_nicht_doppelt(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "episode.mkv"
            path.write_bytes(b"mkv")
            events = []
            fake = SimpleNamespace(
                _cfg={"DeepVerify": "0"},
                _engine=SimpleNamespace(write_stats_tags=True),
                _stats_busy=set(), _metadata_busy=set(),
                _metadata_stats_done={str(path)},
                _mkvpropedit="mkvpropedit",
                after=lambda _delay, callback: callback(),
                _log=lambda *_args: None)

            with patch.object(metadata, "add_stats_tags") as stats_mock:
                RipperApp._post_rip_stats_async(
                    fake, path,
                    after_write=lambda: events.append("hook"),
                    postprod_complete=True)

            stats_mock.assert_not_called()
            self.assertEqual(events, ["hook"])
            self.assertEqual(fake._metadata_stats_done, set())

    def test_pgs_fehler_wird_nicht_gruen_gemeldet(self):
        logs = []
        done = threading.Event()

        def _log(message, color=None):
            logs.append((message, color))
            if "PGS→SRT" in message and ("Fehler" in message or "fertig" in message):
                done.set()

        fake = SimpleNamespace(
            _cfg={"PgsToSrtCmd": "fake-tool"},
            _log=_log,
            after=lambda _delay, callback: callback())
        result = SimpleNamespace(returncode=9, stdout="", stderr="kaputt")

        with patch("subprocess.run", return_value=result):
            RipperApp._maybe_pgs_to_srt(fake, "episode.mkv")
            self.assertTrue(done.wait(2))

        self.assertTrue(any("Fehler" in message for message, _ in logs))
        self.assertFalse(any(message.endswith("fertig.") and color == "DarkGreen"
                             for message, color in logs))

    def test_pgs_abschluss_hook_laeuft_erst_nach_dem_prozess(self):
        events = []
        done = threading.Event()
        fake = SimpleNamespace(
            _cfg={"PgsToSrtCmd": "fake-tool"},
            _log=lambda *_args: None,
            after=lambda _delay, callback: callback())

        def _run(*_args, **_kwargs):
            events.append("pgs")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with patch("subprocess.run", side_effect=_run):
            RipperApp._maybe_pgs_to_srt(
                fake, "episode.mkv",
                on_complete=lambda: (events.append("next"), done.set()))
            self.assertTrue(done.wait(2))

        self.assertEqual(events, ["pgs", "next"])

    def test_pgs_abschluss_hook_bleibt_bei_tk_dispatch_fehler_exakt_einmal(self):
        calls = []
        done = threading.Event()
        fake = SimpleNamespace(
            _cfg={"PgsToSrtCmd": "fake-tool"},
            _log=lambda *_args: None,
            after=lambda *_args: (_ for _ in ()).throw(RuntimeError("Tk weg")))
        result = SimpleNamespace(returncode=0, stdout="", stderr="")

        with patch("subprocess.run", return_value=result):
            RipperApp._maybe_pgs_to_srt(
                fake, "episode.mkv",
                on_complete=lambda: (calls.append("done"), done.set()))
            self.assertTrue(done.wait(2))

        self.assertEqual(calls, ["done"])

    def test_fehlgeschlagene_track_edits_werden_nicht_gruen_geloggt(self):
        with tempfile.TemporaryDirectory() as td:
            propedit = Path(td) / "mkvpropedit.exe"
            propedit.write_bytes(b"tool")
            logs = []
            fake = SimpleNamespace(
                _mkvpropedit=str(propedit), _mkvmerge="mkvmerge",
                _cfg={},
                _log=lambda message, color=None: logs.append((message, color)))
            with patch.object(
                    postprocess, "curate_tracks",
                    return_value=(False, ["Titel -> Episode 1"], "write failed")):
                RipperApp._postprocess_tracks(fake, Path(td) / "episode.mkv")

            self.assertFalse(any(color == "DarkGreen" for _message, color in logs))
            self.assertTrue(any("nicht angewendet" in message
                                for message, _color in logs))


class TestMetadataTransactionWorker(unittest.TestCase):
    def test_kopie_und_vollscan_blockieren_tk_aufruf_nicht(self):
        started = threading.Event()
        release = threading.Event()
        completed = threading.Event()
        calls = []
        fake = SimpleNamespace(
            _metadata_busy=set(), _stats_busy=set(),
            after=lambda _delay, callback: callback(),
            _log=lambda *_args: None)

        def _transaction(**_plan):
            started.set()
            release.wait(2)
            return True, "", {"embedded": True}

        plan = {
            "mkv_path": Path("episode.mkv"),
            "mkvpropedit": "mkvpropedit",
            "mkvmerge": "mkvmerge",
            "ffmpeg": "ffmpeg",
            "embed_meta": {"title": "Test"},
        }
        import time
        with patch.object(main_window, "apply_metadata_transaction",
                          side_effect=_transaction):
            before = time.monotonic()
            launched = RipperApp._run_metadata_transaction_async(
                fake, plan,
                lambda *result: (calls.append(result), completed.set()))
            elapsed = time.monotonic() - before
            self.assertTrue(launched)
            self.assertLess(elapsed, 0.25)
            self.assertTrue(started.wait(1))
            self.assertEqual(calls, [])
            self.assertIn(str(Path("episode.mkv")), fake._metadata_busy)
            release.set()
            self.assertTrue(completed.wait(2))

        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][0])
        self.assertNotIn(str(Path("episode.mkv")), fake._metadata_busy)

    def test_dispatcher_fehler_liefert_abschluss_exakt_einmal(self):
        calls = []
        completed = threading.Event()
        fake = SimpleNamespace(
            _metadata_busy=set(), _stats_busy=set(),
            after=lambda *_args: (_ for _ in ()).throw(RuntimeError("Tk weg")),
            _log=lambda *_args: None)
        plan = {
            "mkv_path": Path("episode.mkv"),
            "mkvpropedit": "mkvpropedit",
            "mkvmerge": "mkvmerge",
            "ffmpeg": "ffmpeg",
            "embed_meta": {"title": "Test"},
        }

        with patch.object(main_window, "apply_metadata_transaction",
                          return_value=(True, "", {})):
            RipperApp._run_metadata_transaction_async(
                fake, plan,
                lambda *result: (calls.append(result), completed.set()))
            self.assertTrue(completed.wait(2))

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], True)
        self.assertEqual(fake._metadata_busy, set())

    def test_auto_transcode_plan_wird_auf_finaldatei_erneut_eingebettet(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            original = root / "episode.mkv"
            final = root / "episode.tc.mkv"
            poster = root / "cover.jpg"
            original.write_bytes(b"original")
            final.write_bytes(b"transcoded")
            poster.write_bytes(b"jpg")
            plans, xmp_paths, stats, completed = [], [], [], []
            pending_plan = {
                "mkv_path": original,
                "mkvpropedit": "mkvpropedit",
                "mkvmerge": "mkvmerge",
                "ffmpeg": "ffmpeg",
                "embed_meta": {"title": "Serie"},
                "poster_path": poster,
                "episode_title": "Pilot",
                "episode_str": "S01E01",
                "total_bitrate": 0,
            }
            fake = SimpleNamespace(
                _pending_final_metadata={str(original): {
                    "plan": pending_plan, "write_xmp": True,
                    "initial_ok": True}},
                _engine=SimpleNamespace(write_stats_tags=True),
                _metadata_busy=set(), _stats_busy=set(),
                after=lambda _delay, callback: callback(),
                _log=lambda *_args: None)

            def _transaction(plan, callback):
                plans.append(dict(plan))
                callback(True, "", {"statistics": True})
                return True

            fake._run_metadata_transaction_async = _transaction
            fake._mark_metadata_stats_complete = lambda path: stats.append(Path(path))

            with patch.object(main_window, "create_xmp_sidecar",
                              side_effect=lambda path, *_args, **_kwargs:
                              (xmp_paths.append(Path(path)) or True)):
                launched = RipperApp._apply_pending_final_metadata_async(
                    fake, original, final, True,
                    lambda: completed.append("done"))

            self.assertTrue(launched)
            self.assertEqual(len(plans), 1)
            self.assertEqual(Path(plans[0]["mkv_path"]), final)
            self.assertTrue(plans[0]["add_statistics"])
            self.assertEqual(xmp_paths, [final])
            self.assertEqual(stats, [final])
            self.assertEqual(completed, ["done"])
            self.assertFalse(poster.exists())
            self.assertEqual(fake._pending_final_metadata, {})


class TestTmdbGenerationGuard(unittest.TestCase):
    def test_veraltete_antwort_wird_verworfen(self):
        delivered = []
        fake = SimpleNamespace(
            _tmdb_gen=4,
            after=lambda _delay, callback: callback())
        RipperApp._tmdb_dispatch(fake, 3, delivered.append, "alt")
        RipperApp._tmdb_dispatch(fake, 4, delivered.append, "aktuell")
        self.assertEqual(delivered, ["aktuell"])

    def test_neuer_fetcher_cancelt_alten(self):
        cancelled = []
        old = SimpleNamespace(cancel=lambda: cancelled.append(True))
        fake = SimpleNamespace(_tmdb=old, _tmdb_gen=7)
        fetcher, generation = RipperApp._replace_tmdb_fetcher(fake, "key")
        self.assertEqual(cancelled, [True])
        self.assertEqual(generation, 8)
        self.assertIs(fake._tmdb, fetcher)

    def test_scan_reset_invalidiert_bereits_gequeue_te_antwort(self):
        delivered = []
        cancelled = []
        fake = SimpleNamespace(
            _tmdb_gen=7,
            _tmdb=SimpleNamespace(cancel=lambda: cancelled.append(True)),
            after=lambda _delay, callback: callback())
        old_generation = fake._tmdb_gen

        RipperApp._invalidate_tmdb_requests(fake)
        RipperApp._tmdb_dispatch(
            fake, old_generation, delivered.append, "alte-disc")

        self.assertEqual(cancelled, [True])
        self.assertEqual(fake._tmdb_gen, 8)
        self.assertEqual(delivered, [])

    def test_alte_disc_dispatch_antwort_wird_verworfen(self):
        delivered = []
        fake = SimpleNamespace(
            _disc_gen=5, after=lambda _delay, callback: callback())
        RipperApp._disc_dispatch(fake, 4, delivered.append, "alt")
        RipperApp._disc_dispatch(fake, 5, delivered.append, "aktuell")
        self.assertEqual(delivered, ["aktuell"])

    def test_jikan_callback_der_alten_disc_wird_verworfen(self):
        callbacks = {}
        delivered = []
        fake = SimpleNamespace(
            _disc_gen=2,
            after=lambda _delay, callback: callback(),
            _lbl_tmdb_status=SimpleNamespace(configure=lambda **_kw: None),
            _log=lambda *_args: None,
            _on_anilist_episodes=lambda titles: delivered.append(titles))
        fake._disc_dispatch = lambda generation, callback, *args: \
            RipperApp._disc_dispatch(fake, generation, callback, *args)

        def _fetch(_mal_id, _total, **kwargs):
            callbacks.update(kwargs)

        with patch.object(anilist, "fetch_episode_titles_async",
                          side_effect=_fetch):
            RipperApp._fetch_anilist_episodes(fake, 123, 2)

        fake._disc_gen += 1
        callbacks["on_success"]({1: "OLD DISC EPISODE"})
        self.assertEqual(delivered, [])

    def test_anime_enrichment_der_alten_disc_wird_verworfen(self):
        queued = []
        ready = threading.Event()
        fake = SimpleNamespace(
            _disc_gen=9, _anime_enrich_running=False, _tmdb_meta={},
            _cfg={"TmdbApiKey": "key"},
            after=lambda _delay, callback: (queued.append(callback), ready.set()),
            _txt_name=SimpleNamespace(get=lambda: "NEW DISC"),
            _txt_year=SimpleNamespace(get=lambda: "2026"),
            _log=lambda *_args: None,
            _render_meta_details=lambda: None,
            _load_poster=lambda *_args: None)

        with patch.object(tmdb, "search_tv", return_value={"id": 1}), \
             patch.object(tmdb, "get_tv_details", return_value={}), \
             patch.object(tmdb, "build_metadata_dict", return_value={
                 "title": "OLD DISC", "genres": ["OLD-GENRE"]}):
            RipperApp._start_anime_detail_enrich(
                fake, ["OLD DISC"], "2000")
            self.assertTrue(ready.wait(2))

        fake._disc_gen += 1
        queued.pop(0)()
        self.assertEqual(fake._tmdb_meta, {})

    def test_anilist_suche_ist_an_disc_und_suchgeneration_gebunden(self):
        callbacks = []
        delivered = []
        fake = SimpleNamespace(
            _disc_gen=3, _anilist_gen=0,
            _txt_name=SimpleNamespace(get=lambda: "Anime"),
            _lbl_tmdb_status=SimpleNamespace(configure=lambda **_kw: None),
            _show_anime_picker=lambda results, auto: delivered.append(results),
            _on_tmdb_error=lambda error: delivered.append(error),
            after=lambda _delay, callback: callback())
        fake._disc_dispatch = lambda generation, callback, *args: \
            RipperApp._disc_dispatch(fake, generation, callback, *args)

        def _search(_name, **kwargs):
            callbacks.append(kwargs)

        with patch.object(anilist, "search_anime_async", side_effect=_search):
            RipperApp._fetch_anilist(fake, auto=True)
            RipperApp._fetch_anilist(fake, auto=True)

        callbacks[0]["on_success"](["OLD SEARCH"])
        self.assertEqual(delivered, [])
        fake._disc_gen += 1
        callbacks[1]["on_success"](["OLD DISC"])
        self.assertEqual(delivered, [])


class TestCleanupSafety(unittest.TestCase):
    def test_dateinamens_aehnliche_recovery_dateien_bleiben_erhalten(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            final = root / "Show.mkv"
            whole = root / "Show_GESAMT_temp.mkv"
            tags = root / "Show.tags.xml"
            final.write_bytes(b"final")
            whole.write_bytes(b"recoverable whole")
            tags.write_text("user data", encoding="utf-8")

            RipperApp._cleanup_rip_leftovers(SimpleNamespace(), final)

            self.assertEqual(whole.read_bytes(), b"recoverable whole")
            self.assertEqual(tags.read_text(encoding="utf-8"), "user data")


if __name__ == "__main__":
    unittest.main(verbosity=2)
