#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer core/tv_identify.py (tvidentify/Gemini-Anbindung).

Deckt die reinen, GUI- und netzfreien Teile ab:
  - parse_batch_results   (echtes batch_results.json-Schema + Randfaelle)
  - build_command         (Default = python -m; Override-Splitting)
  - plex_name             (Plex/Jellyfin-Namensschema)
  - identify_folder       (Schutz-Pfade ohne Subprozess; Subprozess via Stub:
                           Argumentbau + GOOGLE_API_KEY-Env + Ergebnis-Parsing)

Ausfuehren (pytest NICHT noetig):
    python tests/test_tvidentify.py
    pytest tests/test_tvidentify.py
"""
import sys
import json
import tempfile
from pathlib import Path

# Kern-Modul direkt importierbar machen (wie test_ordering.py).
_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import tv_identify as tv     # noqa: E402


# ── parse_batch_results ───────────────────────────────────────────────────────

def test_parse_real_schema():
    # Schema exakt so, wie batch_identifier.py es schreibt.
    data = [
        {"input_file_name": "Show S01E05.mkv",
         "video_file_path": "/x/Show S01E05.mkv",
         "season": 1, "episode": 5,
         "confidence": 94, "subtitles": ["a", "b"],
         "provider": "google", "model": "gemini-2.5-flash"},
        {"input_file_name": "title_t02.mkv",
         "video_file_path": "/x/title_t02.mkv",
         "season": "1", "episode": "6"},          # Strings -> int
    ]
    out = tv.parse_batch_results(json.dumps(data))
    assert len(out) == 2
    assert out[0]["file"] == "Show S01E05.mkv"
    assert out[0]["season"] == 1 and out[0]["episode"] == 5
    assert out[0]["confidence"] == 0.94
    assert out[0]["provider"] == "google"
    assert out[1]["season"] == 1 and out[1]["episode"] == 6   # aus Strings


def test_parse_edge_cases():
    data = [
        {"input_file_name": "a.mkv", "season": None, "episode": None,
         "error": "Could not extract subtitles."},
        {"input_file_name": "b.mkv", "video_file_path": "/x/b.mkv",
         "duplicate_of": "a.mkv", "season": 1, "episode": 2},
        {"input_file_name": "c.mkv", "skipped": True,
         "reason": "Already in expected naming format"},
        "kaputt",                                   # kein Dict -> ignoriert
        {"video_file_path": "/x/d.mkv", "season": 2, "episode": 9},  # file aus Pfad
    ]
    out = tv.parse_batch_results(json.dumps(data))
    assert len(out) == 4                            # "kaputt" faellt raus
    assert out[0]["season"] is None and out[0]["error"].startswith("Could not")
    assert out[1]["duplicate_of"] == "a.mkv"
    assert out[2]["skipped"] is True
    assert out[3]["file"] == "d.mkv"                # Basename aus video_file_path


def test_parse_garbage_returns_empty():
    assert tv.parse_batch_results("not json at all") == []
    assert tv.parse_batch_results("12345") == []    # int, weder Liste noch Dict
    one = tv.parse_batch_results("{}")              # Dict -> 1 leerer Eintrag
    assert isinstance(one, list) and len(one) == 1 and one[0]["season"] is None


def test_parse_from_file():
    d = tempfile.mkdtemp(prefix="tvidtest_")
    p = Path(d) / "batch_results.json"
    p.write_text(json.dumps([{"input_file_name": "z.mkv", "season": 3, "episode": 4}]),
                 encoding="utf-8")
    out = tv.parse_batch_results(str(p))
    assert out and out[0]["season"] == 3 and out[0]["episode"] == 4


# ── build_command ─────────────────────────────────────────────────────────────

def test_build_command_default():
    cmd = tv.build_command("")
    assert cmd[0] == sys.executable
    assert cmd[1:] == ["-m", "tvidentify.batch_identifier"]


def test_build_command_override():
    assert tv.build_command("tvidentify") == ["tvidentify"]
    cmd = tv.build_command("/usr/bin/tvidentify --foo")
    assert cmd[0].endswith("tvidentify") and "--foo" in cmd


# ── plex_name ─────────────────────────────────────────────────────────────────

def test_plex_name():
    assert tv.plex_name(
        "Example Series", 1, 2) == "Example Series S01E02.mkv"
    assert tv.plex_name("X", 10, 11, ".mp4") == "X S10E11.mp4"
    assert tv.plex_name("X", None, 1) == ""         # ungueltig -> leer
    escaped = tv.plex_name("../escaped", 1, 2)
    assert "/" not in escaped and "\\" not in escaped and ".." not in escaped
    assert tv.plex_name("X", 1, 2, "/../evil") == ""


# ── identify_folder: Schutz-Pfade (ohne Subprozess) ───────────────────────────

def test_identify_folder_guards():
    r = tv.identify_folder("/does/not/exist/xyz123", "Show", api_key="k")
    assert r["ok"] is False and "nicht gefunden" in r["error"].lower()
    d = tempfile.mkdtemp(prefix="tvidtest_")
    r2 = tv.identify_folder(d, "", api_key="k")
    assert r2["ok"] is False and "serienname" in r2["error"].lower()


# ── identify_folder: Subprozess via Stub (Args + Env + Parsing) ───────────────

def test_identify_folder_subprocess_stub():
    import types
    import subprocess as _real_sp
    d = tempfile.mkdtemp(prefix="tvidsrc_")
    (Path(d) / "ep1.mkv").write_bytes(b"x")
    captured = {}

    def fake_run(args, **kw):
        captured["args"] = args
        captured["env"] = kw.get("env", {})
        outdir = args[args.index("--output-dir") + 1]
        captured["outdir"] = outdir
        Path(outdir, "batch_results.json").write_text(json.dumps([
            {"input_file_name": "ep1.mkv",
             "video_file_path": str(Path(d) / "ep1.mkv"),
             "season": 1, "episode": 1}]), encoding="utf-8")
        return types.SimpleNamespace(stdout="ok", stderr="", returncode=0)

    tv.subprocess.run = fake_run        # Monkeypatch
    try:
        r = tv.identify_folder(d, "My Show", api_key="SECRET",
                               model="gemini-2.5-flash", provider="google")
    finally:
        tv.subprocess.run = _real_sp.run

    assert r["ok"] is True and r["results"][0]["episode"] == 1
    a = captured["args"]
    assert "--series-name" in a and a[a.index("--series-name") + 1] == "My Show"
    assert "--ocr-engine" in a and a[a.index("--ocr-engine") + 1] == "tesseract"
    assert "--provider" in a and a[a.index("--provider") + 1] == "google"
    assert "--model" in a and a[a.index("--model") + 1] == "gemini-2.5-flash"
    assert captured["env"].get("GOOGLE_API_KEY") == "SECRET"
    assert not Path(captured["outdir"]).exists()


def test_identify_folder_rejects_external_and_changed_paths():
    import types
    import subprocess as _real_sp
    root = Path(tempfile.mkdtemp(prefix="tvidsafe_"))
    outside = root.parent / (root.name + "_outside.mkv")
    inside = root / "inside.mkv"
    inside.write_bytes(b"known")
    outside.write_bytes(b"foreign")

    def fake_run(args, **kw):
        outdir = Path(args[args.index("--output-dir") + 1])
        outdir.joinpath("batch_results.json").write_text(json.dumps([
            {"input_file_name": "inside.mkv",
             "video_file_path": str(inside), "season": 1, "episode": 1},
            {"input_file_name": outside.name,
             "video_file_path": str(outside), "season": 1, "episode": 2},
        ]), encoding="utf-8")
        return types.SimpleNamespace(stdout="ok", stderr="", returncode=0)

    tv.subprocess.run = fake_run
    try:
        result = tv.identify_folder(str(root), "Show", api_key="k")
    finally:
        tv.subprocess.run = _real_sp.run
        outside.unlink(missing_ok=True)
    assert result["ok"] is True
    assert len(result["results"]) == 1
    assert result["results"][0]["path"] == str(inside.resolve())
    assert result["rejected_results"] == 1


def test_safe_rename_requires_containment_identity_and_no_clobber():
    root = Path(tempfile.mkdtemp(prefix="tvidrename_"))
    src = root / "episode.mkv"
    src.write_bytes(b"original")
    identity = tv._file_identity(src)
    ok, err, dst = tv.rename_identified_file(
        root, src, "Show S01E01.mkv", identity)
    assert ok and not err and dst.name == "Show S01E01.mkv"
    assert dst.read_bytes() == b"original" and not src.exists()

    outside = root.parent / (root.name + "_outside.mkv")
    outside.write_bytes(b"foreign")
    try:
        ok2, _err2, _ = tv.rename_identified_file(
            root, outside, "Show S01E02.mkv", tv._file_identity(outside))
        assert ok2 is False and outside.exists()
    finally:
        outside.unlink(missing_ok=True)

    changed = root / "changed.mkv"
    changed.write_bytes(b"before")
    stale = tv._file_identity(changed)
    changed.write_bytes(b"after-change")
    ok3, _err3, _ = tv.rename_identified_file(
        root, changed, "Show S01E03.mkv", stale)
    assert ok3 is False and changed.read_bytes() == b"after-change"
    ok4, _err4, _ = tv.rename_identified_file(
        root, changed, "../escape.mkv", tv._file_identity(changed))
    assert ok4 is False and changed.exists()


def _content_result(path, season, episode):
    return {
        "file": Path(path).name,
        "path": str(Path(path).resolve()),
        "season": season,
        "episode": episode,
        "error": "",
        "duplicate_of": "",
        "skipped": False,
        "source_identity": tv._file_identity(path),
    }


def test_derive_content_order_corrects_full_bijection():
    root = Path(tempfile.mkdtemp(prefix="tvidorder_"))
    files = [root / f"slot{i}.mkv" for i in range(3)]
    for i, path in enumerate(files):
        path.write_bytes(f"episode-{i}".encode("ascii"))
    # Aktuelle Disc-Reihenfolge: 101, 102, 103. Inhaltlich sind die Dateien
    # aber E03, E01, E02 -> richtige Quellenfolge 102, 103, 101.
    results = [
        _content_result(files[0], 2, 3),
        _content_result(files[1], 2, 1),
        _content_result(files[2], 2, 2),
    ]
    evidence = tv.derive_content_order(
        files, [101, 102, 103], results,
        expected_season=2, expected_start=1)
    assert evidence["ok"] is True
    assert evidence["order"] == (102, 103, 101)
    assert evidence["matches_current"] is False
    assert evidence["expected_window_matches"] is True


def test_self_reported_tool_confidence_is_never_a_calibration_proof():
    root = Path(tempfile.mkdtemp(prefix="tvidconfidence_"))
    files = [root / f"slot{i}.mkv" for i in range(2)]
    for i, path in enumerate(files):
        path.write_bytes(f"episode-{i}".encode("ascii"))
    results = [_content_result(files[i], 1, i + 1) for i in range(2)]
    for item in results:
        item["confidence"] = 0.999
    evidence = tv.derive_content_order(files, [10, 20], results)
    assert evidence["ok"] is True
    assert evidence["min_confidence"] == 0.999
    assert evidence["calibrated"] is False
    assert evidence["calibration_reason"] == "upstream_confidence_unkalibriert"


def test_derive_content_order_is_fail_closed():
    root = Path(tempfile.mkdtemp(prefix="tvidorderguard_"))
    files = [root / f"slot{i}.mkv" for i in range(3)]
    for i, path in enumerate(files):
        path.write_bytes(f"episode-{i}".encode("ascii"))
    good = [_content_result(files[i], 1, i + 4) for i in range(3)]

    missing = tv.derive_content_order(files, [1, 2, 3], good[:2])
    assert missing["ok"] is False and missing["reason"] == "unvollstaendig"

    duplicate_episode = [dict(item) for item in good]
    duplicate_episode[2]["episode"] = 5
    dup = tv.derive_content_order(files, [1, 2, 3], duplicate_episode)
    assert dup["ok"] is False and dup["reason"] == "doppelte_episode"

    gap_results = [dict(item) for item in good]
    gap_results[2]["episode"] = 8
    gap = tv.derive_content_order(files, [1, 2, 3], gap_results)
    assert gap["ok"] is False and gap["reason"] == "episodenluecke"

    wrong_season = tv.derive_content_order(
        files, [1, 2, 3], good, expected_season=9)
    assert wrong_season["ok"] is False
    assert wrong_season["reason"] == "falsche_staffel"

    stale = [dict(item) for item in good]
    files[0].write_bytes(b"changed-after-result")
    changed = tv.derive_content_order(files, [1, 2, 3], stale)
    assert changed["ok"] is False and changed["reason"] == "unsicherer_treffer"


def test_identify_folder_subprocess_no_output():
    """Tool laeuft, schreibt aber keine JSON (fehlende Tools/Key) -> ok=False + Hinweis."""
    import types
    import subprocess as _real_sp
    d = tempfile.mkdtemp(prefix="tvidsrc2_")

    def fake_run(args, **kw):
        return types.SimpleNamespace(
            stdout="", stderr="Error: Not all required tools are available.",
            returncode=0)

    tv.subprocess.run = fake_run
    try:
        r = tv.identify_folder(d, "Show", api_key="k")
    finally:
        tv.subprocess.run = _real_sp.run
    assert r["ok"] is False and "tools" in r["error"].lower()


# ── Eingebauter Runner (ohne pytest) ──────────────────────────────────────────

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
