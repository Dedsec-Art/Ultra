#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer den Titel-Guard in core/postprocess.py (gegen Default-/Platzhalter-Titel
wie „Folge 1"/„Titel 1", die MakeMKV hinterlassen kann).

  - looks_like_default_title  (Default erkennen, echte Titel verschonen)
  - container_title           (Segment-Titel aus mkvmerge -J)
  - curate_tracks(desired_title=...)  (setzt info/title nur bei Default)

Ausfuehren:
    python tests/test_titleguard.py
    pytest tests/test_titleguard.py
"""
import sys
import json
import types
import tempfile
from pathlib import Path

_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import postprocess as pp     # noqa: E402


def test_looks_like_default_title():
    for junk in ["Folge 1", "Titel 1", "title_t00", "Episode 12", "Kapitel 3",
                 "Chapter 5", "Disc 2", "", "   ", "Track 1"]:
        assert pp.looks_like_default_title(junk), junk
    for real in [
            "Example Movie (2026)", "Another Movie (2010)", "1917",
            "Example Seven", "Example Classic", "S01E03 - Pilot", "300"]:
        assert not pp.looks_like_default_title(real), real


def test_container_title():
    assert pp.container_title('{"container":{"properties":{"title":"Folge 1"}}}') == "Folge 1"
    assert pp.container_title('{"container":{"properties":{}}}') == ""
    assert pp.container_title("kaputt") == ""


def _json_with_title(title):
    return json.dumps({
        "container": {"properties": {"title": title}},
        "tracks": [
            {"id": 0, "type": "video", "properties": {"language": "und", "default_track": True}},
            {"id": 1, "type": "audio", "properties": {"language": "ger", "default_track": True}},
        ],
    })


def _run_curate_with(title, desired, monkey_json, monkey_run):
    d = tempfile.mkdtemp(prefix="tg_")
    mkv = Path(d) / "Film.mkv"
    mkv.write_bytes(b"x")
    pe = Path(d) / "mkvpropedit"      # muss existieren (Path.exists-Check)
    pe.write_bytes(b"x")
    pp._mkvmerge_json = monkey_json
    captured = {}

    def fake_run(cmd, **kw):
        captured["cmd"] = cmd
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    pp.subprocess.run = fake_run
    try:
        ok, changes, err = pp.curate_tracks(str(mkv), "mkvmerge", str(pe),
                                             set_forced=False, set_default_audio=False,
                                             desired_title=desired)
    finally:
        pass
    return ok, changes, err, captured


def test_curate_sets_title_when_default():
    import subprocess as _sp
    orig_json, orig_run = pp._mkvmerge_json, pp.subprocess.run
    try:
        ok, changes, err, cap = _run_curate_with(
            "Folge 1", "Example Movie (2026)",
            lambda *a, **k: _json_with_title("Folge 1"), None)
        assert ok, err
        assert any("Titel ->" in c for c in changes), changes
        # mkvpropedit-Befehl enthält den synthetischen Zieltitel.
        cmd = cap["cmd"]
        assert "info" in cmd and "title=Example Movie (2026)" in cmd
    finally:
        pp._mkvmerge_json, pp.subprocess.run = orig_json, orig_run


def test_curate_keeps_real_title():
    orig_json, orig_run = pp._mkvmerge_json, pp.subprocess.run
    try:
        # Aktueller Titel ist schon echt -> kein Titel-Edit (und sonst nichts an)
        ok, changes, err, cap = _run_curate_with(
            "Example Movie (2026)", "Example Movie (2026)",
            lambda *a, **k: _json_with_title(
                "Example Movie (2026)"), None)
        assert ok, err
        assert not any("Titel ->" in c for c in changes), changes
        # Keine Aenderung -> mkvpropedit wurde gar nicht aufgerufen
        assert "cmd" not in cap
    finally:
        pp._mkvmerge_json, pp.subprocess.run = orig_json, orig_run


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
