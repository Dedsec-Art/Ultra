"""Zielkollisions-Schutz der Rip-Warteschlange."""
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from ripper_py.core.engine import RipJob
from ripper_py.gui import i18n
from ripper_py.gui.batch_window import BatchEntry, BatchPanel


def _panel_without_tk():
    panel = types.SimpleNamespace()
    panel._lock = threading.Lock()
    panel._queue = []
    panel._refresh_ui = lambda: None
    return panel


class TestBatchTargetSafety(unittest.TestCase):
    def test_bestehendes_ziel_wird_beim_queueing_abgelehnt(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "episode.mkv"
            target.write_bytes(b"bestehend")
            job = RipJob()
            job.output_path = target
            panel = _panel_without_tk()

            with self.assertRaisesRegex(ValueError, "existiert bereits"):
                BatchPanel.add_job(panel, job, "Episode")

            self.assertEqual(panel._queue, [])
            self.assertEqual(target.read_bytes(), b"bestehend")

    def test_doppelte_normalisierte_zielpfade_werden_abgelehnt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            first = RipJob()
            first.output_path = root / "episode.mkv"
            duplicate = RipJob()
            duplicate.output_path = root / "unterordner" / ".." / "episode.mkv"
            panel = _panel_without_tk()

            entry = BatchPanel.add_job(panel, first, "Episode 1")
            with self.assertRaisesRegex(ValueError, "bereits in der Warteschlange"):
                BatchPanel.add_job(panel, duplicate, "Episode doppelt")

            self.assertIs(panel._queue[0], entry)
            self.assertEqual(len(panel._queue), 1)

    def test_queue_progress_captures_iso_phase_before_delayed_tk_render(self):
        with tempfile.TemporaryDirectory() as td:
            ffmpeg = Path(td) / "ffmpeg.exe"
            ffmpeg.write_bytes(b"stub")
            callbacks = []
            progress = types.SimpleNamespace(
                percent=37, phase="ISO vor Rip prüfen")

            class _Engine:
                def __init__(self):
                    self.ffmpeg = str(ffmpeg)
                    self.on_progress = None
                    self.on_done = None

                def start(self, _job):
                    before = len(callbacks)
                    self.on_progress(progress)
                    self.assert_progress_callback = callbacks[before]
                    progress.percent = 0
                    progress.phase = "MakeMKV wird gestartet…"
                    self.assert_progress_callback()
                    self.on_done(True, "", None)
                    return True

            engine = _Engine()
            entry = BatchEntry(RipJob(), "Episode 1")
            panel = types.SimpleNamespace(
                _running=True,
                _lock=threading.Lock(),
                _queue=[entry],
                _current=None,
                _engine=engine,
                _pbar=mock.Mock(),
                _lbl_status=mock.Mock(),
                _refresh_ui=lambda: None,
                _log_line=lambda _message: None,
                after=lambda _delay, callback: callbacks.append(callback),
            )

            BatchPanel._run_queue(panel)

            panel._pbar.set.assert_called_once_with(0.37)
            rendered = i18n.render_text(
                panel._lbl_status.configure.call_args.kwargs["text"],
                language="de")
            self.assertIn("ISO vor Rip prüfen", rendered)
            self.assertIn("37 %", rendered)
            self.assertNotIn("MakeMKV wird gestartet", rendered)


if __name__ == "__main__":
    unittest.main(verbosity=2)
