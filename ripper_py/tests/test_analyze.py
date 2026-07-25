#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer core/analyze.py (Struktur-Analyse, M1 / Phase 1a).

Exit-Kriterium Contract Phase 1a: auf tests/corpus/tv_clean/BDMV liefert der
Analyzer GENAU 4 Episoden-Kandidaten und 1 Play-All-Kandidat, mit gefuellten
Segment-Maps; die MPLS-Parser-Unit-Tests sind gruen. Das Fixture wird
deterministisch erzeugt (fixture_tv_clean.py) – komplett discfrei.

Ausfuehren (beide Wege funktionieren, pytest ist NICHT noetig):
    python tests/test_analyze.py         # eingebauter Runner
    pytest tests/test_analyze.py
"""
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parents[0] / "core"))
sys.path.insert(0, str(_HERE))

import analyze              # noqa: E402
import manifest             # noqa: E402
import fixture_tv_clean     # noqa: E402

_CORPUS = _HERE / "corpus" / "tv_clean"


def _corpus():
    """Fixture deterministisch (neu) erzeugen und Wurzel liefern."""
    fixture_tv_clean.build(_CORPUS)
    return _CORPUS


# ── MPLS-Parser (Laufzeit + Kapitel) ─────────────────────────────────────────

def test_playlist_times_and_chapters():
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "00001.mpls"
        f.write_bytes(fixture_tv_clean.make_mpls([(511, 2517), (512, 2483)], 12))
        dur, chapters = analyze.playlist_times(f)
        assert abs(dur - 5000.0) < 0.01
        assert chapters == 12
        # defensiv: Muell rein -> (0, 0), kein Wurf
        g = Path(td) / "kaputt.mpls"
        g.write_bytes(b"\x00" * 10)
        assert analyze.playlist_times(g) == (0.0, 0)


def test_segment_map_format():
    assert analyze.segment_map(["00511", "00512"]) == "511,512"
    assert analyze.segment_map([]) == ""


# ── Kandidaten-Logik (pure, ohne Dateisystem) ────────────────────────────────

def _pl(stem, clips, dur, chapters=6):
    return {"stem": stem, "playlist": stem + ".mpls", "clips": clips,
            "items": len(clips), "duration_s": float(dur), "chapters": chapters,
            "segment_map": analyze.segment_map(clips)}


def test_dedup_keeps_lowest_mpls():
    c = analyze.build_candidates([
        _pl("00599", ["00511"], 2517),          # Duplikat (hoehere Nummer)
        _pl("00501", ["00511"], 2517),
    ])
    assert [p["stem"] for p in c["episodes"]] == ["00501"]
    dups = [r for r in c["rejected"] if r["reason"] == "duplicate_candidate"]
    assert len(dups) == 1 and dups[0]["playlist"] == "00599.mpls"
    assert dups[0]["kept"] == "00501.mpls"


def test_duration_prior():
    c = analyze.build_candidates([
        _pl("00501", ["00511"], 2517),
        _pl("00900", ["00900"], 32),            # Menue-Loop
        _pl("00801", ["00888"], 9000),          # > 120 min -> Play-All-Kandidat
    ])
    assert [p["stem"] for p in c["episodes"]] == ["00501"]
    reasons = {r["playlist"]: r["reason"] for r in c["rejected"]}
    assert reasons["00900.mpls"] == "runtime_outside_episode_window"
    assert reasons["00801.mpls"] == "structural_playlist"
    assert [p["stem"] for p in c["play_all"]] == ["00801"]


# ── Exit-Kriterium Phase 1a: tv_clean ────────────────────────────────────────

def test_exit_criterion_tv_clean():
    res = analyze.analyze_bdmv(_corpus(), box_id="tv_clean_box",
                               disc_id="TV_CLEAN_D1", expected_count=4)
    assert res["errors"] == [], res["errors"]
    c = res["candidates"]
    # GENAU 4 Episoden-Kandidaten + 1 Play-All (Contract Phase 1a Exit)
    assert len(c["episodes"]) == 4
    assert len(c["play_all"]) == 1
    assert all(p["segment_map"] for p in c["episodes"] + c["play_all"])
    assert c["play_all"][0]["segment_map"] == "511,512,513,514"
    # Die Kandidaten bleiben deterministisch aufgelistet. Der zusätzliche
    # Menü-Body 900 fehlt jedoch in Play-All; damit ist die Play-All-Kette als
    # vollständiger Reihenfolgebeweis bewusst ungültig (fail closed).
    assert c["order"] == ["00501", "00502", "00503", "00504"]
    assert c["order_method"] is None
    assert c["order_confidence"] == "niedrig"
    assert any("keine Reihenfolge" in note for note in c["notes"])
    # Duplikat + Loop korrekt ausgesondert
    reasons = {r["playlist"]: r["reason"] for r in c["rejected"]}
    assert reasons["00599.mpls"] == "duplicate_candidate"
    assert reasons["00900.mpls"] == "runtime_outside_episode_window"
    assert reasons["00800.mpls"] == "structural_playlist"
    assert not c["needs_split"]


def test_artifacts_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        res = analyze.analyze_bdmv(_corpus(), box_id="tv_clean_box",
                                   disc_id="TV_CLEAN_D1", out_dir=td)
        assert res["ok"], res["errors"]
        out = Path(td)
        assert (out / "disc_manifest.json").exists()
        assert (out / "playlist_candidates.json").exists()
        data, errs = manifest.load_disc_manifest(out / "disc_manifest.json")
        assert errs == [], errs
        assert len(data["episodes"]) == 4
        for e in data["episodes"]:
            # analyze-Stand: Identifikation null, MKV (source_file) noch unbekannt
            assert e["status"] is None and e["source_file"] is None
            assert e["segment_map"]


def test_missing_bdmv_reports_error():
    res = analyze.analyze_bdmv(r"C:\gibt\es\nicht")
    assert not res["ok"] and res["errors"]


# ── Eingebauter Runner (ohne pytest) ──────────────────────────────────────────

def _run():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    passed = 0
    failed = 0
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
