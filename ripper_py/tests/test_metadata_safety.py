"""Sicherheits- und Nebenläufigkeitstests für MKV-Metadaten."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ripper_py.core import metadata


class TestMetadataTempFiles(unittest.TestCase):
    def test_tags_nutzen_eindeutige_tempdatei_und_werden_entfernt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mkv = root / "episode.mkv"
            tool = root / "mkvpropedit.exe"
            mkv.write_bytes(b"mkv")
            tool.write_bytes(b"tool")
            seen = {}

            def _run(args, **kwargs):
                tag_arg = next(x for x in args if str(x).startswith("global:"))
                tag_path = Path(str(tag_arg).split(":", 1)[1])
                seen["path"] = tag_path
                seen["exists_during_run"] = tag_path.is_file()
                return SimpleNamespace(returncode=0, stderr="")

            with patch.object(metadata.subprocess, "run", side_effect=_run), \
                 patch("ripper_py.core.postprocess.validate_media_output",
                       return_value=(True, "")):
                ok, err = metadata.embed_metadata(
                    mkv, str(tool), {"year": "2026"},
                    mkvmerge="mkvmerge", ffmpeg="ffmpeg")

            self.assertTrue(ok, err)
            self.assertTrue(seen["exists_during_run"])
            self.assertNotEqual(seen["path"], mkv.with_suffix(".tags.xml"))
            self.assertFalse(seen["path"].exists())

    def test_malformed_meta_wirft_nie(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mkv = root / "episode.mkv"
            tool = root / "mkvpropedit.exe"
            mkv.write_bytes(b"mkv")
            tool.write_bytes(b"tool")
            ok, err = metadata.embed_metadata(mkv, str(tool), object())
            self.assertFalse(ok)
            self.assertIn("Metadaten", err)

    def test_alle_oeffentlichen_helfer_bleiben_bei_scalaren_fail_closed(self):
        self.assertEqual(metadata.filter_meta(42, []), {})
        self.assertEqual(metadata.filter_meta(None, object()), {})
        self.assertFalse(metadata.add_stats_tags(None, None)[0])
        self.assertFalse(metadata.create_xmp_sidecar(None, 42))
        self.assertEqual(metadata.extract_srt(None, None, object()),
                         (False, None))

    def test_xmp_rename_ueberschreibt_keine_vorhandene_sidecar(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            old_mkv = root / "old.mkv"
            new_mkv = root / "new.mkv"
            old_xmp = Path(str(old_mkv) + ".xmp")
            new_xmp = Path(str(new_mkv) + ".xmp")
            old_xmp.write_bytes(b"old sidecar")
            new_xmp.write_bytes(b"foreign sidecar")

            with patch.object(metadata.os, "name", "nt"):
                metadata.rename_xmp_with_mkv(old_mkv, new_mkv)

            self.assertEqual(old_xmp.read_bytes(), b"old sidecar")
            self.assertEqual(new_xmp.read_bytes(), b"foreign sidecar")

    def test_malformed_meta_werte_verlassen_embed_nicht_als_exception(self):
        class _Broken:
            def __bool__(self):
                raise RuntimeError("kaputte Wahrheit")

            def __str__(self):
                raise RuntimeError("kaputter Text")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mkv = root / "episode.mkv"
            tool = root / "mkvpropedit.exe"
            mkv.write_bytes(b"mkv")
            tool.write_bytes(b"tool")

            ok, err = metadata.embed_metadata(
                mkv, str(tool), {"title": _Broken(), "year": _Broken()})

        self.assertFalse(ok)
        self.assertTrue(err)

    def test_tags_xml_bleibt_bei_kaputten_werten_und_bitrate_fail_closed(self):
        class _Broken:
            def __bool__(self):
                raise RuntimeError("kaputte Wahrheit")

            def __str__(self):
                raise RuntimeError("kaputter Text")

        xml = metadata._build_tags_xml(
            {"title": _Broken(), "cast": ["Lesbar", _Broken()]},
            episode_title=_Broken(), episode_str=_Broken(),
            total_bitrate="keine Zahl")
        xml_with_episode = metadata._build_tags_xml(
            {}, episode_title="Lesbare Folge", episode_str=_Broken())

        self.assertIn("<Tags>", xml)
        self.assertIn("Lesbar", xml)
        self.assertNotIn("<Name>BPS</Name>", xml)
        self.assertIn("Lesbare Folge", xml_with_episode)


class TestTransactionalMetadata(unittest.TestCase):
    def _paths(self, root):
        source = Path(root) / "episode.mkv"
        tool = Path(root) / "mkvpropedit.exe"
        source.write_bytes(b"ORIGINAL-MKV")
        tool.write_bytes(b"tool")
        return source, tool

    def test_tool_korrumpiert_staging_und_rc_fehler_original_bleibt_bytegenau(self):
        with tempfile.TemporaryDirectory() as td:
            source, tool = self._paths(td)

            def _run(args, **_kwargs):
                stage = Path(args[1])
                self.assertNotEqual(stage, source)
                stage.write_bytes(b"KORRUPT")
                return SimpleNamespace(returncode=9, stderr="kaputt")

            with patch.object(metadata.subprocess, "run", side_effect=_run):
                ok, err = metadata.add_stats_tags(
                    source, str(tool), mkvmerge="mkvmerge", ffmpeg="ffmpeg")

            self.assertFalse(ok)
            self.assertIn("kaputt", err)
            self.assertEqual(source.read_bytes(), b"ORIGINAL-MKV")
            self.assertEqual(list(Path(td).glob("*.partial.mkv")), [])

    def test_timeout_nach_korruption_original_bleibt_bytegenau(self):
        with tempfile.TemporaryDirectory() as td:
            source, tool = self._paths(td)

            def _timeout(args, **_kwargs):
                Path(args[1]).write_bytes(b"ABGESCHNITTEN")
                raise metadata.subprocess.TimeoutExpired(args, 1)

            with patch.object(metadata.subprocess, "run", side_effect=_timeout):
                ok, _err = metadata.add_stats_tags(
                    source, str(tool), mkvmerge="mkvmerge", ffmpeg="ffmpeg")

            self.assertFalse(ok)
            self.assertEqual(source.read_bytes(), b"ORIGINAL-MKV")
            self.assertEqual(list(Path(td).glob("*.partial.mkv")), [])

    def test_erfolg_validiert_gegen_original_und_committed_atomar(self):
        with tempfile.TemporaryDirectory() as td:
            source, tool = self._paths(td)
            seen = {}

            def _run(args, **_kwargs):
                stage = Path(args[1])
                stage.write_bytes(b"VALID-METADATA-MKV")
                return SimpleNamespace(returncode=0, stderr="")

            def _validate(output, mkvmerge, ffmpeg, source_path=None,
                          expected_audio_delta=None):
                seen["output"] = Path(output)
                seen["source"] = Path(source_path)
                seen["delta"] = expected_audio_delta
                return True, ""

            with patch.object(metadata.subprocess, "run", side_effect=_run), \
                 patch("ripper_py.core.postprocess.validate_media_output",
                       side_effect=_validate):
                ok, err = metadata.add_stats_tags(
                    source, str(tool), mkvmerge="mkvmerge", ffmpeg="ffmpeg")

            self.assertTrue(ok, err)
            self.assertEqual(source.read_bytes(), b"VALID-METADATA-MKV")
            self.assertEqual(seen["source"], source)
            self.assertNotEqual(seen["output"], source)
            self.assertEqual(seen["delta"], 0)
            self.assertEqual(list(Path(td).glob("*.partial.mkv")), [])

    def test_spur_oder_paketvalidierung_verweigert_commit(self):
        with tempfile.TemporaryDirectory() as td:
            source, tool = self._paths(td)

            def _run(args, **_kwargs):
                Path(args[1]).write_bytes(b"STRUCTURALLY-WRONG")
                return SimpleNamespace(returncode=0, stderr="")

            with patch.object(metadata.subprocess, "run", side_effect=_run), \
                 patch("ripper_py.core.postprocess.validate_media_output",
                       return_value=(False, "Spurverlust / Paketfehler")):
                ok, err = metadata.embed_metadata(
                    source, str(tool), {"title": "Test"},
                    mkvmerge="mkvmerge", ffmpeg="ffmpeg")

            self.assertFalse(ok)
            self.assertIn("Spurverlust", err)
            self.assertEqual(source.read_bytes(), b"ORIGINAL-MKV")
            self.assertEqual(list(Path(td).glob("*.partial.mkv")), [])

    def test_embed_und_header_scrub_teilen_eine_staging_kopie(self):
        with tempfile.TemporaryDirectory() as td:
            source, tool = self._paths(td)
            targets = []

            def _run(args, **_kwargs):
                targets.append(Path(args[1]))
                return SimpleNamespace(returncode=0, stderr="")

            with patch.object(metadata.subprocess, "run", side_effect=_run), \
                 patch.object(metadata.shutil, "copy2",
                              wraps=metadata.shutil.copy2) as copy_mock, \
                 patch("ripper_py.core.postprocess.validate_media_output",
                       return_value=(True, "")) as validate_mock:
                ok, err, info = metadata.apply_metadata_transaction(
                    source, str(tool), "mkvmerge", "ffmpeg",
                    embed_meta={"title": "Test"},
                    header_edits={"delete_date": True})

            self.assertTrue(ok, err)
            self.assertTrue(info["embedded"])
            self.assertTrue(info["header"])
            self.assertEqual(copy_mock.call_count, 1)
            self.assertEqual(validate_mock.call_count, 1)
            self.assertEqual(len(targets), 2)
            self.assertEqual(targets[0], targets[1])
            self.assertNotEqual(targets[0], source)

    def test_commit_race_bewahrt_fremdpfad_original_und_validierte_stage(self):
        with tempfile.TemporaryDirectory() as td:
            source, tool = self._paths(td)
            root = Path(td)
            real_move = metadata._move_metadata_no_clobber
            injected = False

            def _run(args, **_kwargs):
                Path(args[1]).write_bytes(b"VALID-METADATA-MKV")
                return SimpleNamespace(returncode=0, stderr="")

            def _move_with_race(src, dst):
                nonlocal injected
                src_path, dst_path = Path(src), Path(dst)
                real_move(src_path, dst_path)
                if (not injected and src_path == source
                        and dst_path.name == "source-before-commit.mkv"):
                    injected = True
                    source.write_bytes(b"FOREIGN-FILE")

            with patch.object(metadata.subprocess, "run", side_effect=_run), \
                 patch("ripper_py.core.postprocess.validate_media_output",
                       return_value=(True, "")), \
                 patch.object(metadata, "_move_metadata_no_clobber",
                              side_effect=_move_with_race):
                ok, err = metadata.add_stats_tags(
                    source, str(tool), mkvmerge="mkvmerge", ffmpeg="ffmpeg")

            self.assertFalse(ok)
            self.assertTrue(injected)
            self.assertEqual(source.read_bytes(), b"FOREIGN-FILE")
            preserved = list(root.glob("episode.source-preserved*.mkv"))
            validated = list(root.glob("episode.metadata-validated*.mkv"))
            self.assertEqual(len(preserved), 1, err)
            self.assertEqual(len(validated), 1, err)
            self.assertEqual(preserved[0].read_bytes(), b"ORIGINAL-MKV")
            self.assertEqual(validated[0].read_bytes(), b"VALID-METADATA-MKV")

    def test_symlink_und_nichtdatei_werden_fail_closed_abgelehnt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source, tool = self._paths(td)
            self.assertIsNone(metadata._file_signature(root))
            link = root / "link.mkv"
            try:
                link.symlink_to(source)
            except OSError as exc:
                self.skipTest(f"Symlink nicht verfuegbar: {exc}")

            with patch.object(metadata.subprocess, "run") as run_mock:
                ok, _err = metadata.add_stats_tags(
                    link, str(tool), mkvmerge="mkvmerge", ffmpeg="ffmpeg")

            self.assertFalse(ok)
            run_mock.assert_not_called()
            self.assertEqual(source.read_bytes(), b"ORIGINAL-MKV")


if __name__ == "__main__":
    unittest.main(verbosity=2)
