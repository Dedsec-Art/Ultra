#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer core/addaudio.py (mehrere Audiospuren + Auto-Sync):
  - guess_lang               (Sprache aus Dateiname)
  - build_merge_cmd          (mkvmerge-Befehl: --language/--track-name/--sync/--default)
  - correlation_offset_ms    (Kreuzkorrelation gegen BEKANNTEN Versatz – Vorzeichen!)

Ausfuehren:
    python tests/test_addaudio.py
    pytest tests/test_addaudio.py
"""
import sys
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import addaudio as aa     # noqa: E402


def test_guess_lang():
    assert aa.guess_lang("Movie.German.DTS.ac3") == "ger"
    assert aa.guess_lang("film_de_5.1.eac3") == "ger"
    assert aa.guess_lang("Movie.English.ac3") == "eng"
    assert aa.guess_lang("audio_jp.flac") == "jpn"
    assert aa.guess_lang("commentary.mka") == "und"


def test_build_merge_cmd():
    adds = [
        {"file": "de.ac3", "lang": "ger", "name": "Deutsch 5.1",
         "track_id": 3, "delay_ms": -120, "default": True},
        {"file": "it.dts", "lang": "ita", "name": "", "track_id": 7,
         "delay_ms": 0, "default": False},
    ]
    cmd = aa.build_merge_cmd("mkvmerge", "movie.mkv", "out.mkv", adds)
    assert cmd[:4] == ["mkvmerge", "-o", "out.mkv", "movie.mkv"]
    # erste Zusatzspur
    assert "--language" in cmd and "3:ger" in cmd
    assert "3:Deutsch 5.1" in cmd
    assert "3:-120" in cmd                       # --sync delay
    assert "3:yes" in cmd                        # default an
    assert "de.ac3" in cmd and "it.dts" in cmd
    # zweite Spur ohne name/delay -> kein --track-name, kein --sync, default no
    assert "7:ita" in cmd and "7:no" in cmd
    # Jede externe Datei liefert exakt eine Audiospur und keinerlei Fremdinhalte.
    assert cmd.count("--audio-tracks") == 2
    assert cmd.count("--no-video") == 2
    for flag in ("--no-subtitles", "--no-buttons", "--no-track-tags",
                 "--no-chapters", "--no-attachments", "--no-global-tags"):
        assert cmd.count(flag) == 2


def test_build_merge_cmd_skips_empty():
    cmd = aa.build_merge_cmd("mkvmerge", "m.mkv", "o.mkv",
                             [{"file": "", "lang": "ger"}])
    assert cmd == ["mkvmerge", "-o", "o.mkv", "m.mkv"]


def test_identify_single_audio_track_uses_real_track_id():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool = root / "mkvmerge.exe"
        media = root / "audio.mkv"
        tool.write_bytes(b"tool")
        media.write_bytes(b"media")
        payload = {"tracks": [
            {"id": 1, "type": "video"},
            {"id": 5, "type": "audio"},
            {"id": 9, "type": "subtitles"},
        ]}
        result = SimpleNamespace(returncode=0, stdout=json.dumps(payload),
                                 stderr="")
        with patch.object(aa.subprocess, "run", return_value=result) as run:
            track_id, error = aa.identify_single_audio_track(tool, media)
        assert track_id == 5 and error == ""
        assert run.call_args.args[0] == [str(tool), "-J", str(media)]


def test_identify_audio_fails_closed_for_none_or_ambiguous():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool = root / "mkvmerge.exe"
        media = root / "audio.mkv"
        tool.write_bytes(b"tool")
        media.write_bytes(b"media")
        samples = [
            {"tracks": [{"id": 0, "type": "video"}]},
            {"tracks": [{"id": 2, "type": "audio"},
                        {"id": 4, "type": "audio"}]},
            {"tracks": [{"id": True, "type": "audio"}]},
            {"tracks": 42},
        ]
        for payload in samples:
            result = SimpleNamespace(returncode=0, stdout=json.dumps(payload),
                                     stderr="")
            with patch.object(aa.subprocess, "run", return_value=result):
                track_id, error = aa.identify_single_audio_track(tool, media)
            assert track_id is None and error


def test_prepare_additions_is_transactional():
    items = [{"file": "one.ac3"}, {"file": "ambiguous.mkv"}]
    with patch.object(aa, "identify_single_audio_track",
                      side_effect=[(6, ""), (None, "zwei Spuren")]):
        prepared, error = aa.prepare_additions("mkvmerge", items)
    assert prepared == []
    assert "ambiguous.mkv" in error


def test_add_audio_uses_identified_id_not_caller_guess():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool = root / "mkvmerge.exe"
        source = root / "source.mkv"
        external = root / "external.mka"
        output = root / "output.mkv"
        tool.write_bytes(b"tool")
        source.write_bytes(b"source")
        external.write_bytes(b"external")
        captured = []

        def _popen(cmd, **_kwargs):
            captured.append(cmd)
            Path(cmd[cmd.index("-o") + 1]).write_bytes(b"merged output")
            return SimpleNamespace(
                stdout=[], returncode=0,
                wait=lambda timeout=None: None,
                kill=lambda: None)

        with patch.object(aa, "identify_single_audio_track",
                          return_value=(6, "")), \
             patch.object(aa.subprocess, "Popen", side_effect=_popen):
            ok, error = aa.add_audio(
                tool, source, output,
                [{"file": external, "track_id": 99, "lang": "ger"}])

        assert ok, error
        cmd = captured[0]
        assert cmd[cmd.index("--audio-tracks") + 1] == "6"
        assert "99:ger" not in cmd
        assert output.read_bytes() == b"merged output"


def test_build_and_add_audio_never_guess_or_overwrite_source():
    assert isinstance(
        aa.build_merge_cmd(object(), object(), object(), object()), list)
    with tempfile.TemporaryDirectory() as td:
        source = Path(td) / "source.mkv"
        tool = Path(td) / "mkvmerge.exe"
        source.write_bytes(b"valuable original")
        tool.write_bytes(b"tool")
        ok, error = aa.add_audio(
            tool, source, source, [{"file": "external.ac3"}])
    assert not ok
    assert "Quell" in error


def test_correlation_known_shift():
    import numpy as np
    rng = np.random.default_rng(7)
    sr = 8000
    ref = rng.standard_normal(sr * 4)            # 4 s Rauschen
    K = 400                                       # other um 400 Samples SPÄTER (= 50 ms)
    other = np.zeros_like(ref)
    other[K:] = ref[:ref.size - K]
    delay, conf = aa.correlation_offset_ms(ref, other, sr)
    # other liegt 50 ms später -> mkvmerge muss um -50 ms vorziehen
    assert delay is not None
    assert abs(delay - (-50)) <= 2, f"delay={delay} (erwartet ~-50)"
    assert conf > 0.3

    # Gegenrichtung: other 50 ms FRÜHER -> +50 ms
    other2 = np.zeros_like(ref)
    other2[:ref.size - K] = ref[K:]
    delay2, _ = aa.correlation_offset_ms(ref, other2, sr)
    assert abs(delay2 - 50) <= 2, f"delay2={delay2} (erwartet ~+50)"


def test_correlation_no_numpy_graceful():
    # Bei sehr kurzen Eingaben -> (None, 0.0), nie Absturz
    d, c = aa.correlation_offset_ms([1.0], [1.0], 8000)
    assert d is None and c == 0.0


def _transaction_fixture(root):
    tool = root / "mkvmerge.exe"
    source = root / "episode.mkv"
    external = root / "german.ac3"
    tool.write_bytes(b"tool")
    source.write_bytes(b"valuable original")
    external.write_bytes(b"external audio")
    prepared = [{"file": str(external), "track_id": 4, "lang": "ger"}]
    return tool, source, prepared


def test_transaction_source_swap_preserves_original_foreign_and_validated_output():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool, source, prepared = _transaction_fixture(root)

        def _merge(_tool, snapshot, output, _items, **_kwargs):
            assert Path(snapshot).read_bytes() == b"valuable original"
            Path(output).write_bytes(b"fully validated merged output")
            foreign = root / "foreign.mkv"
            foreign.write_bytes(b"foreign race winner")
            foreign.replace(source)
            return True, ""

        validations = []

        def _validate(output, snapshot):
            validations.append((Path(output), Path(snapshot)))
            assert Path(snapshot).read_bytes() == b"valuable original"
            return True, ""

        with patch.object(aa, "_merge_audio_to_stage", side_effect=_merge):
            ok, error, info = aa.add_audio_transaction(
                tool, source, prepared, replace=True,
                prepare=lambda _snapshot, items: (items, ""),
                validator=_validate)

        assert not ok
        assert "ausgetauscht" in error
        assert info["validated"] and info["source_changed"]
        assert source.read_bytes() == b"foreign race winner"
        assert Path(info["source_recovery"]).read_bytes() == b"valuable original"
        assert Path(info["output_recovery"]).read_bytes() == b"fully validated merged output"
        assert validations and validations[0][1] != source


def test_transaction_separate_late_target_race_never_clobbers_and_retries_unique():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool, source, prepared = _transaction_fixture(root)
        predictable = root / "episode.addaudio.mkv"
        real_rename = aa.os.rename
        raced = {"done": False}

        def _merge(_tool, _snapshot, output, _items, **_kwargs):
            Path(output).write_bytes(b"validated separate output")
            return True, ""

        def _rename(src, dst):
            if Path(dst) == predictable and not raced["done"]:
                raced["done"] = True
                predictable.write_bytes(b"late foreign target")
            return real_rename(src, dst)

        with patch.object(aa, "_merge_audio_to_stage", side_effect=_merge), \
             patch.object(aa.os, "rename", side_effect=_rename):
            ok, error, info = aa.add_audio_transaction(
                tool, source, prepared, replace=False,
                prepare=lambda _snapshot, items: (items, ""),
                validator=lambda _output, _snapshot: (True, ""))

        assert ok, error
        assert predictable.read_bytes() == b"late foreign target"
        final = Path(info["final_path"])
        assert final != predictable
        assert final.read_bytes() == b"validated separate output"
        assert source.read_bytes() == b"valuable original"


def test_transaction_replace_commit_race_preserves_all_three_files():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool, source, prepared = _transaction_fixture(root)
        real_rename = aa.os.rename
        injected = {"done": False}

        def _merge(_tool, _snapshot, output, _items, **_kwargs):
            Path(output).write_bytes(b"validated replacement")
            return True, ""

        def _rename(src, dst):
            result = real_rename(src, dst)
            if (Path(src) == source
                    and Path(dst).name == "source-before-commit.mkv"
                    and not injected["done"]):
                injected["done"] = True
                source.write_bytes(b"late foreign source")
            return result

        with patch.object(aa, "_merge_audio_to_stage", side_effect=_merge), \
             patch.object(aa.os, "rename", side_effect=_rename):
            ok, error, info = aa.add_audio_transaction(
                tool, source, prepared, replace=True,
                prepare=lambda _snapshot, items: (items, ""),
                validator=lambda _output, _snapshot: (True, ""))

        assert not ok
        assert "nicht übernommen" in error or "Commit" in error
        assert source.read_bytes() == b"late foreign source"
        assert Path(info["output_recovery"]).read_bytes() == b"validated replacement"
        assert Path(info["source_recovery"]).read_bytes() == b"valuable original"


def test_snapshot_cleanup_race_never_unlinks_last_original_copy():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tool, source, prepared = _transaction_fixture(root)
        real_rename = aa.os.rename
        injected = {"done": False}

        def _merge(_tool, _snapshot, output, _items, **_kwargs):
            Path(output).write_bytes(b"validated separate output")
            return True, ""

        def _rename(src, dst):
            result = real_rename(src, dst)
            if (Path(src) == source
                    and Path(dst).name == "source-cleanup-claim.mkv"
                    and not injected["done"]):
                injected["done"] = True
                source.write_bytes(b"cleanup race winner")
            return result

        with patch.object(aa, "_merge_audio_to_stage", side_effect=_merge), \
             patch.object(aa.os, "rename", side_effect=_rename):
            ok, error, info = aa.add_audio_transaction(
                tool, source, prepared, replace=False,
                prepare=lambda _snapshot, items: (items, ""),
                validator=lambda _output, _snapshot: (True, ""))

        assert not ok
        assert error
        assert source.read_bytes() == b"cleanup race winner"
        assert Path(info["final_path"]).read_bytes() == b"validated separate output"
        assert Path(info["source_recovery"]).read_bytes() == b"valuable original"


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
