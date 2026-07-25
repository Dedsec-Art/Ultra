import inspect
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ripper_py.core import engine
from ripper_py.core import makemkv_log as ml


class _FinishedMakeMKVProcess:
    returncode = 2

    def poll(self):
        return self.returncode


class IncrementalMakeMKVLogTests(unittest.TestCase):
    def test_byte_offset_and_remainder_emit_each_line_once(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "makemkv.log"
            # Split both a line and a multi-byte UTF-8 character across polls.
            log.write_bytes(b"PRGV:50,0,100\r\nMSG:1,1,0,\"Gr\xc3")
            cursor = ml.new_cursor()
            lines, cursor = ml.read_incremental_lines(log, cursor)
            self.assertEqual(lines, ["PRGV:50,0,100"])
            self.assertTrue(cursor["remainder"].endswith(b"\xc3"))

            with open(log, "ab") as fh:
                fh.write(b"\xb6\xc3\x9fe\"\n")
            lines, cursor = ml.read_incremental_lines(log, cursor)
            self.assertEqual(lines, ['MSG:1,1,0,"Größe"'])

            lines, cursor = ml.read_incremental_lines(log, cursor)
            self.assertEqual(lines, [])
            self.assertEqual(cursor["offset"], log.stat().st_size)

    def test_flush_emits_only_a_final_partial_line(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "makemkv.log"
            log.write_bytes(b"PRGT:done")
            lines, cursor = ml.read_incremental_lines(log, ml.new_cursor())
            self.assertEqual(lines, [])
            lines, cursor = ml.read_incremental_lines(log, cursor, flush=True)
            self.assertEqual(lines, ["PRGT:done"])
            self.assertEqual(cursor["remainder"], b"")

    def test_truncation_resets_cursor_instead_of_missing_new_log(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "makemkv.log"
            log.write_bytes(b"old-one\nold-two\n")
            _lines, cursor = ml.read_incremental_lines(log, ml.new_cursor())
            log.write_bytes(b"new\n")
            lines, cursor = ml.read_incremental_lines(log, cursor)
            self.assertEqual(lines, ["new"])
            self.assertEqual(cursor["offset"], 4)

    def test_chunk_and_remainder_are_bounded(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "makemkv.log"
            log.write_bytes(b"x" * 200)
            lines, cursor = ml.read_incremental_lines(
                log, ml.new_cursor(), max_bytes=80, max_remainder_bytes=10)
            self.assertEqual(lines, [])
            self.assertEqual(cursor["offset"], 80)
            self.assertEqual(len(cursor["remainder"]), 10)
            self.assertEqual(cursor["dropped_remainder_bytes"], 70)

            # The tail of a discarded overlong line must never be interpreted
            # as a complete MakeMKV event when its newline finally arrives.
            with open(log, "ab") as fh:
                fh.write(b"\nPRGV:1,0,2\n")
            emitted = []
            while not ml.cursor_caught_up(log, cursor):
                batch, cursor = ml.read_incremental_lines(
                    log, cursor, max_bytes=80, max_remainder_bytes=10)
                emitted.extend(batch)
            self.assertNotIn("x" * 10, emitted)
            self.assertIn("PRGV:1,0,2", emitted)

    def test_tail_never_reads_the_whole_large_file(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "makemkv.log"
            log.write_bytes((b"old line\n" * 1000) + b"final error\n")
            tail = ml.read_log_tail(log, max_bytes=64)
            self.assertIn("final error", tail)
            self.assertLessEqual(len(tail.encode("utf-8")), 64)
            self.assertNotIn("old line\nold line\nold line\nold line\nold line\nold line\nold line", tail)

    def test_missing_and_malformed_inputs_never_throw(self):
        lines, cursor = ml.read_incremental_lines(
            "Z:/definitely/missing.log", {"offset": "bad",
                                           "remainder": object()})
        self.assertEqual(lines, [])
        self.assertEqual(cursor["offset"], 0)
        self.assertEqual(ml.read_log_tail(None), "")


class MakeMKVRobotParserTests(unittest.TestCase):
    def test_progress_parser_is_strict_and_bounded(self):
        self.assertEqual(engine._makemkv_progress_percent(
            "PRGV:50,0,100"), 50)
        self.assertEqual(engine._makemkv_progress_percent(
            "PRGV:1000,0,100"), 99)
        self.assertIsNone(engine._makemkv_progress_percent("PRGV:x,0,10"))
        self.assertIsNone(engine._makemkv_progress_percent("PRGV:1,0,0"))
        self.assertIsNone(engine._makemkv_progress_percent(None))

    def test_error_message_and_disc_error_parsers_never_throw(self):
        self.assertEqual(engine._makemkv_error_message(
            'MSG:123,1,0,"Lesen fehlgeschlagen"'), "Lesen fehlgeschlagen")
        self.assertEqual(engine._makemkv_error_message("MSG:broken"), "")
        self.assertTrue(engine._has_disc_error("fatal I/O error"))
        self.assertFalse(engine._has_disc_error(None))

    def test_rip_loop_no_longer_reads_entire_log_repeatedly(self):
        source = inspect.getsource(engine.RipEngine._do_makemkv_rip)
        self.assertIn("read_incremental_lines", source)
        self.assertIn("read_log_tail", source)
        self.assertNotIn("log_file.read_text", source)
        self.assertNotIn("content = f.read()", source)

    def test_every_makemkv_retry_revalidates_source_before_spawn(self):
        ripper = engine.RipEngine(
            "makemkvcon64.exe", "mkvmerge.exe", "mkvpropedit.exe",
            lambda _progress: None, lambda *_args: None, lambda *_args: None)
        job = engine.RipJob()
        job.title_id = 7
        progress = engine.RipProgress()
        events = []

        def validate(*_args, **_kwargs):
            events.append("validate")
            return "disc:2"

        def spawn(*_args, **_kwargs):
            events.append("spawn")
            return _FinishedMakeMKVProcess()

        with tempfile.TemporaryDirectory() as td, mock.patch.object(
                engine, "makemkv_source_for_job",
                side_effect=validate) as source_check, mock.patch.object(
                    engine.subprocess, "Popen",
                    side_effect=spawn) as popen, mock.patch.object(
                        engine.time, "sleep"), mock.patch.object(
                            engine, "log_error"):
            ok, path, error = ripper._do_makemkv_rip(
                job, Path(td), progress, 0.0)

        self.assertFalse(ok)
        self.assertIsNone(path)
        self.assertIn("3", error)
        self.assertEqual(engine.RIP_RETRY_COUNT, source_check.call_count)
        self.assertEqual(engine.RIP_RETRY_COUNT, popen.call_count)
        self.assertEqual(
            ["validate", "spawn"] * engine.RIP_RETRY_COUNT, events)

    def test_every_retry_reports_iso_preflight_before_spawn(self):
        events = []

        def report(current):
            events.append(("progress", str(current.phase),
                           int(current.percent)))

        ripper = engine.RipEngine(
            "makemkvcon64.exe", "mkvmerge.exe", "mkvpropedit.exe",
            report, lambda *_args: None, lambda *_args: None)
        job = engine.RipJob()
        job.iso_path = r"C:\disc.iso"
        job.iso_fingerprint = "iso4:" + ("a" * 64)
        job.title_id = 7
        progress = engine.RipProgress()
        callbacks = []

        def validate(*_args, **kwargs):
            callback = kwargs.get("on_progress")
            self.assertTrue(callable(callback))
            callbacks.append(callback)
            events.append(("validate", len(callbacks), 0))
            callback(50, 100, "rip_preflight")
            return r"iso:C:\disc.iso"

        def spawn(*_args, **_kwargs):
            events.append(("spawn", str(progress.phase),
                           int(progress.percent)))
            return _FinishedMakeMKVProcess()

        with tempfile.TemporaryDirectory() as td, mock.patch.object(
                engine, "makemkv_source_for_job",
                side_effect=validate) as source_check, mock.patch.object(
                    engine.subprocess, "Popen",
                    side_effect=spawn), mock.patch.object(
                        engine.time, "sleep"), mock.patch.object(
                            engine, "log_error"):
            ok, path, error = ripper._do_makemkv_rip(
                job, Path(td), progress, 0.0)

        self.assertFalse(ok)
        self.assertIsNone(path)
        self.assertIn("3", error)
        self.assertEqual(engine.RIP_RETRY_COUNT, len(callbacks))
        self.assertEqual(engine.RIP_RETRY_COUNT, source_check.call_count)
        for call in source_check.call_args_list:
            self.assertTrue(call.kwargs.get("on_progress"))

        validate_positions = [
            index for index, event in enumerate(events)
            if event[0] == "validate"]
        spawn_positions = [
            index for index, event in enumerate(events)
            if event[0] == "spawn"]
        self.assertEqual(engine.RIP_RETRY_COUNT, len(spawn_positions))
        for validate_pos, spawn_pos in zip(validate_positions,
                                           spawn_positions):
            between = events[validate_pos + 1:spawn_pos]
            self.assertTrue(any(
                kind == "progress"
                and "ISO vor Rip" in phase
                and percent == 50
                for kind, phase, percent in between))
            self.assertTrue(any(
                kind == "progress"
                and "MakeMKV" in phase
                and "gestartet" in phase
                for kind, phase, _percent in between))
            self.assertIn("MakeMKV", events[spawn_pos][1])
            self.assertIn("gestartet", events[spawn_pos][1])

    def test_retry_stops_before_spawn_when_source_is_no_longer_valid(self):
        ripper = engine.RipEngine(
            "makemkvcon64.exe", "mkvmerge.exe", "mkvpropedit.exe",
            lambda _progress: None, lambda *_args: None, lambda *_args: None)
        job = engine.RipJob()
        progress = engine.RipProgress()

        with tempfile.TemporaryDirectory() as td, mock.patch.object(
                engine, "makemkv_source_for_job",
                side_effect=["disc:2", None]) as source_check, mock.patch.object(
                    engine.subprocess, "Popen",
                    return_value=_FinishedMakeMKVProcess()) as popen, mock.patch.object(
                        engine.time, "sleep"), mock.patch.object(
                            engine, "log_error"):
            ok, path, error = ripper._do_makemkv_rip(
                job, Path(td), progress, 0.0)

        self.assertFalse(ok)
        self.assertIsNone(path)
        self.assertIn("Quelle", error)
        self.assertEqual(2, source_check.call_count)
        self.assertEqual(1, popen.call_count)


if __name__ == "__main__":
    unittest.main()
