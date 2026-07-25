"""Fail-closed-Grenztests für externe mkvmerge-/ffprobe-Daten."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from ripper_py.core import postprocess


class TestPostprocessMalformedInputs(unittest.TestCase):
    def test_strukturell_falsches_json_wirft_nie(self):
        track_samples = (
            "[]",
            '{"tracks": 42}',
            '{"tracks": [1, {"type": "audio", "properties": 42}]}',
        )
        for sample in track_samples:
            with self.subTest(parser="tracks", sample=sample):
                self.assertIsInstance(postprocess.parse_tracks(sample), list)

        self.assertEqual(postprocess.container_title("[]"), "")
        self.assertEqual(
            postprocess.parse_ffprobe_streams('{"streams": 42}'), {})
        self.assertEqual(
            postprocess.detect_hdr('{"streams": [1]}'), "")

    def test_pure_helfer_bleiben_bei_scalaren_fail_closed(self):
        samples = (None, 42, object(), {"x": 1})
        for sample in samples:
            with self.subTest(sample=type(sample).__name__):
                self.assertIsInstance(
                    postprocess.decide_forced_edits(sample), list)
                chosen, edits = postprocess.decide_audio_edits(sample, sample)
                self.assertIsNone(chosen)
                self.assertIsInstance(edits, list)
                self.assertIsInstance(postprocess.is_commentary(sample), bool)
                self.assertIsInstance(
                    postprocess.looks_like_default_title(sample), bool)
                self.assertIsInstance(postprocess.is_hdr(sample), bool)

    def test_wrapper_mit_malformed_pfaden_wirft_nie(self):
        ok, changes, error = postprocess.curate_tracks(
            object(), object(), object(), desired_title=object())
        self.assertFalse(ok)
        self.assertEqual(changes, [])
        self.assertTrue(error)
        self.assertEqual(postprocess.read_tracks(object(), object()), [])

    def test_kurze_sprachpraeferenz_matcht_dreistelligen_trackcode(self):
        tracks = [
            {"id": 0, "type": "audio", "type_index": 1,
             "lang": "eng", "name": ""},
            {"id": 1, "type": "audio", "type_index": 2,
             "lang": "ger", "name": ""},
        ]
        chosen = postprocess.choose_default_audio(tracks, ("de",))
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["id"], 1)

    def test_transcode_output_braucht_spuren_und_paket_vollscan(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "out.mkv"
            output.write_bytes(b"mehr-als-acht-bytes")
            tracks = [{"type": "video"}, {"type": "audio"}]
            with patch.object(postprocess, "read_tracks", return_value=tracks), \
                 patch.object(postprocess, "packet_scan", return_value=(
                     False, ["File ended prematurely"])):
                ok, error = postprocess.validate_media_output(
                    output, "mkvmerge", "ffmpeg")
            self.assertFalse(ok)
            self.assertIn("prematurely", error)

    def test_transcode_output_darf_keine_quellspuren_verlieren(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "source.mkv"
            output = Path(td) / "out.mkv"
            source.write_bytes(b"source-mehr-als-acht-bytes")
            output.write_bytes(b"output-mehr-als-acht-bytes")
            source_tracks = ([{"type": "video"}]
                             + [{"type": "audio"}] * 3
                             + [{"type": "subtitles"}] * 2)
            output_tracks = [{"type": "video"}, {"type": "audio"}]

            def _tracks(path, _mkvmerge):
                return source_tracks if Path(path) == source else output_tracks

            with patch.object(postprocess, "read_tracks",
                              side_effect=_tracks), \
                 patch.object(postprocess, "packet_scan",
                              return_value=(True, [])):
                ok, error = postprocess.validate_media_output(
                    output, "mkvmerge", "ffmpeg", source_path=source)

            self.assertFalse(ok)
            self.assertIn("Audio 3->1", error)
            self.assertIn("Untertitel 2->0", error)

    def test_addaudio_output_braucht_exakt_angeforderten_audiozuwachs(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "source.mkv"
            output = Path(td) / "out.mkv"
            source.write_bytes(b"source-mehr-als-acht-bytes")
            output.write_bytes(b"output-mehr-als-acht-bytes")
            source_tracks = ([{"type": "video"}]
                             + [{"type": "audio"}] * 2
                             + [{"type": "subtitles"}])

            def _run(output_audio_count):
                output_tracks = ([{"type": "video"}]
                                 + [{"type": "audio"}] * output_audio_count
                                 + [{"type": "subtitles"}])

                def _tracks(path, _mkvmerge):
                    return source_tracks if Path(path) == source else output_tracks

                with patch.object(postprocess, "read_tracks",
                                  side_effect=_tracks), \
                     patch.object(postprocess, "packet_scan",
                                  return_value=(True, [])):
                    return postprocess.validate_media_output(
                        output, "mkvmerge", "ffmpeg", source_path=source,
                        expected_audio_delta=1)

            ok, error = _run(3)
            self.assertTrue(ok, error)
            ok, error = _run(4)
            self.assertFalse(ok)
            self.assertIn("Audio erwartet 3, gefunden 4", error)

    def test_audiozuwachs_ohne_quellvergleich_wird_abgelehnt(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "out.mkv"
            output.write_bytes(b"output-mehr-als-acht-bytes")
            with patch.object(postprocess, "read_tracks", return_value=[
                    {"type": "video"}, {"type": "audio"}]):
                ok, error = postprocess.validate_media_output(
                    output, "mkvmerge", "ffmpeg", expected_audio_delta=1)
            self.assertFalse(ok)
            self.assertIn("Quelldatei", error)

    def test_curate_tracks_meldet_fehlgeschlagenes_edit_nicht_als_aenderung(self):
        with tempfile.TemporaryDirectory() as td:
            propedit = Path(td) / "mkvpropedit.exe"
            propedit.write_bytes(b"tool")
            raw = ('{"container":{"properties":{"title":"Folge 1"}},'
                   '"tracks":[{"id":0,"type":"video","properties":{}}]}')
            result = type("Result", (), {
                "returncode": 2, "stderr": "write failed", "stdout": ""})()
            with patch.object(postprocess, "_mkvmerge_json",
                              return_value=raw), \
                 patch.object(postprocess.subprocess, "run",
                              return_value=result):
                ok, changes, error = postprocess.curate_tracks(
                    "episode.mkv", "mkvmerge", propedit,
                    desired_title="Episode 1 – Pilot")

            self.assertFalse(ok)
            self.assertEqual(changes, [])
            self.assertIn("write failed", error)


if __name__ == "__main__":
    unittest.main(verbosity=2)
