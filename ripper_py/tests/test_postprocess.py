#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer core/postprocess.py (Spur-Heuristiken + Verify, GUI-/netzfrei).

  - parse_tracks            (mkvmerge -J -> Track-Dicts, type_index je Typ)
  - decide_forced_edits     (nur eindeutige Forced-Signale)
  - choose_default_audio    (bevorzugte Sprache, Kommentar uebersprungen)
  - decide_audio_edits      (Default-Flags korrekt setzen/zuruecknehmen)
  - build_propedit_cmd      (mkvpropedit-Befehlsbau)
  - parse_prefer_langs      (Sprachliste)
  - parse_ffprobe_streams   (Stream-Vorhandensein)
  - summarize_decode_errors (Decode-Test-Auswertung)

Ausfuehren:
    python tests/test_postprocess.py
    pytest tests/test_postprocess.py
"""
import sys
import json
from pathlib import Path

_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import postprocess as pp     # noqa: E402


# Realistische mkvmerge -J Struktur: Video, DE-Haupt-Audio (nicht default),
# EN-Kommentar (default!), DE-Voll-Untertitel, DE-Forced-Untertitel (ohne Flag).
_MKVJSON = json.dumps({"tracks": [
    {"id": 0, "type": "video", "codec": "HEVC",
     "properties": {"language": "und", "number": 1, "default_track": True}},
    {"id": 1, "type": "audio", "codec": "DTS-HD",
     "properties": {"language": "ger", "number": 2, "default_track": False,
                    "track_name": ""}},
    {"id": 2, "type": "audio", "codec": "AC-3",
     "properties": {"language": "eng", "number": 3, "default_track": True,
                    "track_name": "Director's Commentary"}},
    {"id": 3, "type": "subtitles", "codec": "PGS",
     "properties": {"language": "ger", "number": 4, "forced_track": False,
                    "track_name": ""}},
    {"id": 4, "type": "subtitles", "codec": "PGS",
     "properties": {"language": "ger", "number": 5, "forced_track": False,
                    "track_name": "Forced"}},
]})


def test_parse_tracks():
    ts = pp.parse_tracks(_MKVJSON)
    assert len(ts) == 5
    a = [t for t in ts if t["type"] == "audio"]
    s = [t for t in ts if t["type"] == "subtitles"]
    assert [t["type_index"] for t in a] == [1, 2]      # a1, a2
    assert [t["type_index"] for t in s] == [1, 2]      # s1, s2
    assert a[0]["lang"] == "ger" and a[1]["name"] == "Director's Commentary"
    assert pp.selector(a[1]) == "track:a2"
    assert pp.selector(s[1]) == "track:s2"


def test_parse_tracks_garbage():
    assert pp.parse_tracks("not json") == []
    assert pp.parse_tracks("{}") == []


def test_is_commentary():
    assert pp.is_commentary("Director's Commentary")
    assert pp.is_commentary("Audiokommentar von X")
    assert not pp.is_commentary("Deutsch DTS-HD MA 7.1")
    assert not pp.is_commentary("")


def test_decide_forced_edits():
    ts = pp.parse_tracks(_MKVJSON)
    edits = pp.decide_forced_edits(ts)
    # Nur die mit Namen 'Forced' (s2) wird geflaggt; s1 nicht.
    assert edits == [("track:s2", "flag-forced", "1")]


def test_decide_forced_edits_already_flagged():
    data = json.dumps({"tracks": [
        {"id": 0, "type": "subtitles", "codec": "PGS",
         "properties": {"language": "ger", "forced_track": True, "track_name": ""}},
    ]})
    # forced_track schon True -> keine Aenderung noetig.
    assert pp.decide_forced_edits(pp.parse_tracks(data)) == []


def test_choose_default_audio_prefers_german_skips_commentary():
    ts = pp.parse_tracks(_MKVJSON)
    chosen = pp.choose_default_audio(ts, ("de", "ger", "deu"))
    assert chosen is not None and chosen["lang"] == "ger"
    assert pp.selector(chosen) == "track:a1"            # nicht der EN-Kommentar


def test_decide_audio_edits():
    ts = pp.parse_tracks(_MKVJSON)
    sel, edits = pp.decide_audio_edits(ts, ("de", "ger", "deu"))
    assert sel == "track:a1"
    # a1 wird default (1), a2 (Kommentar, war default) wird zurueckgesetzt (0).
    assert ("track:a1", "flag-default", "1") in edits
    assert ("track:a2", "flag-default", "0") in edits


def test_decide_audio_edits_noop_when_correct():
    data = json.dumps({"tracks": [
        {"id": 0, "type": "audio", "codec": "DTS",
         "properties": {"language": "ger", "default_track": True, "track_name": ""}},
        {"id": 1, "type": "audio", "codec": "AC3",
         "properties": {"language": "eng", "default_track": False, "track_name": ""}},
    ]})
    sel, edits = pp.decide_audio_edits(pp.parse_tracks(data), ("de", "ger", "deu"))
    assert sel == "track:a1" and edits == []           # schon korrekt


def test_build_propedit_cmd():
    cmd = pp.build_propedit_cmd("mkvpropedit", "/x/a.mkv",
                                [("track:s2", "flag-forced", "1"),
                                 ("track:a1", "flag-default", "1")])
    assert cmd[:2] == ["mkvpropedit", "/x/a.mkv"]
    assert "--edit" in cmd and "track:s2" in cmd and "flag-forced=1" in cmd
    assert pp.build_propedit_cmd("mkvpropedit", "/x/a.mkv", []) == []


def test_parse_prefer_langs():
    assert pp.parse_prefer_langs("de, en;ja") == ("de", "en", "ja")
    assert pp.parse_prefer_langs("") == pp.DEFAULT_PREFER_LANGS
    assert pp.parse_prefer_langs("  ") == pp.DEFAULT_PREFER_LANGS


def test_parse_ffprobe_streams():
    j = json.dumps({"streams": [
        {"codec_type": "video"}, {"codec_type": "audio"},
        {"codec_type": "audio"}, {"codec_type": "subtitle"}]})
    info = pp.parse_ffprobe_streams(j)
    assert info["has_video"] and info["has_audio"]
    assert info["n_audio"] == 2 and info["n_sub"] == 1
    # Fehlende Audiospur
    j2 = json.dumps({"streams": [{"codec_type": "video"}]})
    info2 = pp.parse_ffprobe_streams(j2)
    assert info2["has_video"] and not info2["has_audio"]
    assert pp.parse_ffprobe_streams("kaputt") == {}


def test_summarize_decode_errors():
    assert pp.summarize_decode_errors("") == (True, [])
    ok, errs = pp.summarize_decode_errors(
        "[hevc @ 0x] error while decoding\nframe 12 corrupt\n")
    assert ok is False and len(errs) == 2


# ── Runner ────────────────────────────────────────────────────────────────────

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
