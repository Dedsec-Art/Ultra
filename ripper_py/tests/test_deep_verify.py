"""Regressionstests für ehrliche Drei-Zustands-Verifikation."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ripper_py.core import postprocess as pp


class TestDeepVerify(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.mkv = root / "episode.mkv"
        self.mkv.write_bytes(b"content is irrelevant for mocked tools")
        self.ffmpeg = root / "ffmpeg.exe"
        self.ffprobe = root / "ffprobe.exe"
        self.ffmpeg.write_bytes(b"tool")
        self.ffprobe.write_bytes(b"tool")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fehlende_tools_sind_nicht_gruen(self):
        status, issues = pp.deep_verify(
            self.mkv, self.mkv.parent / "fehlt-ffmpeg",
            self.mkv.parent / "fehlt-ffprobe")
        self.assertIsNone(status)
        self.assertTrue(any("ffmpeg fehlt" in x for x in issues))
        self.assertTrue(any("ffprobe fehlt" in x for x in issues))

    def test_beide_pruefungen_erfolgreich(self):
        probe_json = json.dumps({"streams": [
            {"codec_type": "video"}, {"codec_type": "audio"}]})
        results = [
            SimpleNamespace(returncode=0, stdout=probe_json, stderr=""),
            SimpleNamespace(returncode=0, stdout="", stderr=""),
        ]
        with patch.object(pp.subprocess, "run", side_effect=results):
            status, issues = pp.deep_verify(self.mkv, self.ffmpeg, self.ffprobe)
        self.assertIs(status, True)
        self.assertEqual(issues, [])

    def test_decode_mappt_alle_video_und_audiospuren(self):
        probe_json = json.dumps({"streams": [
            {"codec_type": "video"}, {"codec_type": "audio"},
            {"codec_type": "audio"}]})
        calls = []

        def _run(command, **kwargs):
            calls.append(command)
            if len(calls) == 1:
                return SimpleNamespace(returncode=0, stdout=probe_json,
                                       stderr="")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with patch.object(pp.subprocess, "run", side_effect=_run):
            status, issues = pp.deep_verify(self.mkv, self.ffmpeg, self.ffprobe)

        self.assertIs(status, True)
        self.assertEqual(issues, [])
        self.assertIn(["-map", "0:v?"],
                      [calls[1][i:i + 2] for i in range(len(calls[1]) - 1)])
        self.assertIn(["-map", "0:a?"],
                      [calls[1][i:i + 2] for i in range(len(calls[1]) - 1)])

    def test_fehlende_audiospur_ist_fehler(self):
        probe_json = json.dumps({"streams": [{"codec_type": "video"}]})
        results = [
            SimpleNamespace(returncode=0, stdout=probe_json, stderr=""),
            SimpleNamespace(returncode=0, stdout="", stderr=""),
        ]
        with patch.object(pp.subprocess, "run", side_effect=results):
            status, issues = pp.deep_verify(self.mkv, self.ffmpeg, self.ffprobe)
        self.assertIs(status, False)
        self.assertIn("keine Audiospur", issues)

    def test_decode_exit_ohne_stderr_ist_fehler(self):
        probe_json = json.dumps({"streams": [
            {"codec_type": "video"}, {"codec_type": "audio"}]})
        results = [
            SimpleNamespace(returncode=0, stdout=probe_json, stderr=""),
            SimpleNamespace(returncode=7, stdout="", stderr=""),
        ]
        with patch.object(pp.subprocess, "run", side_effect=results):
            status, issues = pp.deep_verify(self.mkv, self.ffmpeg, self.ffprobe)
        self.assertIs(status, False)
        self.assertTrue(any("Exit 7" in x for x in issues))

    def test_tool_exception_ist_nicht_pruefbar(self):
        with patch.object(pp.subprocess, "run", side_effect=OSError("kaputt")):
            status, issues = pp.deep_verify(self.mkv, self.ffmpeg, self.ffprobe)
        self.assertIsNone(status)
        self.assertTrue(issues)


class TestPacketScan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.mkv = root / "episode.mkv"
        self.ffmpeg = root / "ffmpeg.exe"
        self.mkv.write_bytes(b"fixture")
        self.ffmpeg.write_bytes(b"tool")

    def tearDown(self):
        self.tmp.cleanup()

    def test_mappt_alle_streams_und_schreibt_nur_ins_nullgeraet(self):
        result = SimpleNamespace(returncode=0, stdout="", stderr="")
        with patch.object(pp.subprocess, "run", return_value=result) as run:
            status, issues = pp.packet_scan(self.mkv, self.ffmpeg)

        self.assertIs(status, True)
        self.assertEqual(issues, [])
        command = run.call_args.args[0]
        self.assertIn("-xerror", command)
        self.assertIn("-map", command)
        self.assertEqual(command[command.index("-map") + 1], "0")
        self.assertEqual(command[-1], pp.os.devnull)

    def test_premature_endmeldung_ist_harter_fehler(self):
        result = SimpleNamespace(
            returncode=1, stdout="", stderr="File ended prematurely")
        with patch.object(pp.subprocess, "run", return_value=result):
            status, issues = pp.packet_scan(self.mkv, self.ffmpeg)

        self.assertIs(status, False)
        self.assertTrue(any("prematurely" in issue for issue in issues))

    def test_ohne_ffmpeg_ist_scan_nicht_gruen(self):
        status, issues = pp.packet_scan(
            self.mkv, self.mkv.parent / "missing-ffmpeg")
        self.assertIsNone(status)
        self.assertTrue(issues)


if __name__ == "__main__":
    unittest.main(verbosity=2)
