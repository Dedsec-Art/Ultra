#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer #2–#5 (Benachrichtigung, HDR-Erkennung, Komprimieren/Lautheit):
  - notifications.parse_apprise_urls
  - postprocess.detect_hdr / is_hdr
  - transcode.pick_encoder / build_handbrake_cmd / build_loudnorm_cmd / parse_percent

Ausfuehren:
    python tests/test_postprod.py
    pytest tests/test_postprod.py
"""
import sys
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import notifications as nf   # noqa: E402
import transcode as tc       # noqa: E402
import postprocess as pp     # noqa: E402


# ── Benachrichtigung ──────────────────────────────────────────────────────────

def test_parse_apprise_urls():
    assert nf.parse_apprise_urls("a, b\nc;d") == ["a", "b", "c", "d"]
    assert nf.parse_apprise_urls("  tgram://x/y  ") == ["tgram://x/y"]
    assert nf.parse_apprise_urls("") == []
    assert nf.parse_apprise_urls(None) == []


def test_send_notification_no_urls():
    ok, info = nf.send_notification("", "T", "B")
    assert ok is False and "keine" in info.lower()


# ── HDR-Erkennung ─────────────────────────────────────────────────────────────

def _vid(transfer="", side=None):
    st = {"codec_type": "video", "color_transfer": transfer}
    if side:
        st["side_data_list"] = side
    return json.dumps({"streams": [st]})


def test_detect_hdr():
    assert pp.detect_hdr(_vid("smpte2084")) == "HDR10"
    assert pp.detect_hdr(_vid("arib-std-b67")) == "HLG"
    assert pp.detect_hdr(_vid("bt709")) == "SDR"
    assert pp.detect_hdr(_vid("smpte2084",
                              [{"side_data_type": "DOVI configuration record"}])) == "Dolby Vision"
    assert pp.detect_hdr(_vid("smpte2084",
                              [{"side_data_type": "HDR Dynamic Metadata SMPTE2094-40 (HDR10+)"}])) == "HDR10+"
    assert pp.detect_hdr("kaputt") == ""


def test_is_hdr():
    assert pp.is_hdr("HDR10") and pp.is_hdr("Dolby Vision") and pp.is_hdr("HLG")
    assert not pp.is_hdr("SDR") and not pp.is_hdr("") and not pp.is_hdr(None)


# ── Transcode-Befehlsbau ──────────────────────────────────────────────────────

def test_pick_encoder():
    assert tc.pick_encoder("x265", False) == "x265"
    assert tc.pick_encoder("x265", True) == "x265_10bit"
    assert tc.pick_encoder("av1", False) == "svt_av1"
    assert tc.pick_encoder("av1", True) == "svt_av1_10bit"
    assert tc.pick_encoder("x264", True) == "x264"


def test_build_handbrake_cmd():
    cmd = tc.build_handbrake_cmd("HandBrakeCLI", "in.mkv", "out.mkv",
                                 codec="x265", quality=22, preset="slow", hdr=True)
    assert cmd[:1] == ["HandBrakeCLI"]
    assert "-i" in cmd and "in.mkv" in cmd and "out.mkv" in cmd
    assert "x265_10bit" in cmd
    assert "22" in cmd and "slow" in cmd
    assert "--all-audio" in cmd and "copy" in cmd and "--all-subtitles" in cmd


def test_build_loudnorm_cmd():
    cmd = tc.build_loudnorm_cmd("ffmpeg", "in.mkv", "out.mkv")
    j = " ".join(cmd)
    assert "loudnorm=I=-16" in j
    assert "-c:v" in cmd and "copy" in cmd          # Video bleibt 1:1
    assert "-c:s" in cmd                             # Untertitel bleiben
    assert "-c:a" in cmd                             # Audio wird neu kodiert
    # Alle CPU-Kerne fuer den Audio-Schritt, aber Video weiterhin nur kopiert
    assert cmd[cmd.index("-threads") + 1] == "0"
    assert cmd[cmd.index("-c:v") + 1] == "copy"
    assert "-n" in cmd and "-y" not in cmd             # nie Fremdziel ueberschreiben


def test_parse_percent():
    assert tc.parse_percent("Encoding: task 1 of 1, 42.50 %") == 42.5
    assert tc.parse_percent("  5,3 %") == 5.3
    assert tc.parse_percent("keine Zahl hier") is None
    assert tc.parse_percent("120 %") is None         # ausserhalb 0..100
    assert tc.parse_percent("100 %") == 100.0


def test_run_command_cancel_bleibt_bei_stiller_ausgabe_reaktionsfaehig():
    start = time.monotonic()
    command = [sys.executable, "-c",
               "import os,time; os.close(1); os.close(2); time.sleep(30)"]
    ok, error = tc.run_command(
        command, cancel=lambda: time.monotonic() - start >= 0.2)
    assert ok is False and "abgebrochen" in error.lower()
    assert time.monotonic() - start < 5


def test_run_command_timeout_bleibt_bei_stiller_ausgabe_reaktionsfaehig():
    start = time.monotonic()
    command = [sys.executable, "-c",
               "import os,time; os.close(1); os.close(2); time.sleep(30)"]
    ok, error = tc.run_command(command, timeout=0.2)
    assert ok is False and "zeitueberschreitung" in error.lower()
    assert time.monotonic() - start < 5


def test_separate_ausgabe_ueberschreibt_keine_fremde_tc_datei():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        source = root / "episode.mkv"
        source.write_bytes(b"source")
        foreign = root / "episode.tc.mkv"
        foreign.write_bytes(b"foreign")
        work, stage, error = tc.reserve_staging_output(source, "transcode")
        assert error == "" and stage is not None
        stage.write_bytes(b"validated output")

        ok, published, info = tc.commit_validated_output(
            stage, source, tc.file_identity(source), replace=False,
            separate_path=foreign)

        assert ok is True and info == ""
        assert published is not None and published != foreign
        assert published.read_bytes() == b"validated output"
        assert foreign.read_bytes() == b"foreign"
        assert source.read_bytes() == b"source"
        assert tc.release_staging_directory(work) is True


def test_encoder_startet_nie_mit_bereits_belegtem_ziel():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool = root / "tool.exe"
        source = root / "episode.mkv"
        target = root / "occupied.mkv"
        tool.write_bytes(b"tool")
        source.write_bytes(b"source")
        target.write_bytes(b"foreign")
        with patch.object(tc, "run_command") as runner:
            hb_ok, hb_error = tc.transcode_file(tool, source, target)
            ff_ok, ff_error = tc.normalize_file(tool, source, target)
        assert hb_ok is False and ff_ok is False
        assert "existiert" in hb_error and "existiert" in ff_error
        assert target.read_bytes() == b"foreign"
        runner.assert_not_called()


def test_windows_commit_funktioniert_ohne_hardlinks():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        source = root / "stage.mkv"
        destination = root / "final.mkv"
        source.write_bytes(b"validated")
        with patch.object(tc.os, "name", "nt"), \
             patch.object(tc.os, "link",
                          side_effect=OSError("hardlinks unsupported")) as link:
            tc._move_no_replace(source, destination)
        link.assert_not_called()
        assert destination.read_bytes() == b"validated"
        assert not source.exists()


def test_commit_race_bewahrt_fremde_datei_original_und_ausgabe():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        source = root / "episode.mkv"
        source.write_bytes(b"original")
        expected = tc.file_identity(source)
        work, stage, error = tc.reserve_staging_output(source, "transcode")
        assert error == "" and stage is not None
        stage.write_bytes(b"validated output")
        real_move = tc._move_no_replace
        moves = []

        def raced_move(src, dst):
            moves.append((Path(src), Path(dst)))
            if len(moves) == 2:
                source.write_bytes(b"foreign arrived during commit")
            return real_move(src, dst)

        with patch.object(tc, "_move_no_replace", side_effect=raced_move):
            ok, published, info = tc.commit_validated_output(
                stage, source, expected, replace=True,
                separate_path=root / "episode.tc.mkv")

        assert ok is False and published is not None
        assert source.read_bytes() == b"foreign arrived during commit"
        assert published.read_bytes() == b"validated output"
        preserved = list(root.glob("episode.source-preserved-*.mkv"))
        assert len(preserved) == 1
        assert preserved[0].read_bytes() == b"original"
        assert "separat" in info.lower()
        assert tc.release_staging_directory(work) is True


def test_transcode_original_wird_nie_automatisch_geloescht():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        source = root / "episode.mkv"
        source.write_bytes(b"original")
        expected = tc.file_identity(source)
        work, stage, error = tc.reserve_staging_output(source, "transcode")
        assert error == "" and stage is not None
        stage.write_bytes(b"validated output")
        real_unlink = Path.unlink
        attempted = False

        def watched_unlink(path, *args, **kwargs):
            nonlocal attempted
            if Path(path).name == "source-before-commit.mkv":
                attempted = True
            return real_unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", autospec=True,
                          side_effect=watched_unlink):
            ok, published, info = tc.commit_validated_output(
                stage, source, expected, replace=True,
                separate_path=root / "episode.tc.mkv")

        assert attempted is False and ok is True
        assert published == source
        assert source.read_bytes() == b"validated output"
        preserved = list(root.glob("episode.source-preserved-*.mkv"))
        assert len(preserved) == 1
        assert preserved[0].read_bytes() == b"original"
        assert "sicherheitskopie" in info.lower()
        assert tc.release_staging_directory(work) is True


def _run():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    passed = failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except Exception as e:
            print(f"  FAIL  {t.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{passed} bestanden, {failed} fehlgeschlagen, {len(tests)} gesamt")
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if _run() else 1)
