#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer die Phase-1b-Kette: bridge, verify_tmdb, content_id, identify, name.

Deckt die Contract-Exit-Kriterien Phase 1b ab (soweit ohne Laufwerk prüfbar):
  - EIN Anker bestätigt ohne Relativordnungs-Beweis nur sich selbst
  - alle Episoden nur mit jeweils eigenem, starken Content-ID-Anker
  - Caller-behauptete Relativordnungs-Dicts sind niemals Ground Truth
  - fehlender/mehrdeutiger Anker -> flagged, NIE geraten
  - Laufzeit ausserhalb der PAL-Toleranz -> flagged
  - FileBot wird fuer flagged/rejected NIE aufgerufen (Plan enthaelt nur confirmed)
  - jede benannte Datei lief ueber die Segment-Map-Bruecke (INV-2)
  - Fehlbestand -> IMMER flagged: count_shortfall (INV-3)
  - Cache nur Content-ID-verifiziert (INV-5)

Ausfuehren:  python tests/test_pipeline1b.py   (oder pytest)
"""
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parents[0] / "core"))
sys.path.insert(0, str(_HERE))

import analyze              # noqa: E402
import bridge               # noqa: E402
import content_id           # noqa: E402
import identify             # noqa: E402
import manifest             # noqa: E402
import name as name_mod     # noqa: E402
import verify_tmdb          # noqa: E402
import fixture_tv_clean     # noqa: E402

_CORPUS = _HERE / "corpus" / "tv_clean"


def _candidates():
    fixture_tv_clean.build(_CORPUS)
    res = analyze.analyze_bdmv(_CORPUS, box_id="tv_clean_box",
                               disc_id="TV_CLEAN_D1")
    assert res["errors"] == [], res["errors"]
    return res["candidates"], res["manifest"]


def _expected(count=4, runtime=2520):
    eps = list(range(1, count + 1))
    return {"episodes": eps, "count": count, "season": 1,
            "runtimes_s": {e: runtime for e in eps}, "errors": []}


_ANCHOR = {"00501.mpls": {"season": 1, "episode": 1,
                          "confidence": 0.97, "method": "demo"}}


def _claimed_relative_proof(candidates):
    """Formal plausibles, aber untrusted Caller-Dict (darf nie propagieren)."""
    return {
        "validated": True,
        "order": [p["playlist"] for p in candidates["episodes"]],
        "source": "fixture_play_all",
    }


def _anchors_for_all(candidates, confidence=0.97):
    return {
        p["playlist"]: {"season": 1, "episode": index,
                        "confidence": confidence, "method": "demo"}
        for index, p in enumerate(candidates["episodes"], start=1)
    }


class _ExplodingMapping(Mapping):
    def __getitem__(self, key):
        raise RuntimeError("getitem boom")

    def __iter__(self):
        raise RuntimeError("iter boom")

    def __len__(self):
        raise RuntimeError("len boom")


class _ExplodingValue:
    def __bool__(self):
        raise RuntimeError("bool boom")

    def __iter__(self):
        raise RuntimeError("iter boom")

    def __int__(self):
        raise RuntimeError("int boom")

    def __float__(self):
        raise RuntimeError("float boom")


# ── bridge ────────────────────────────────────────────────────────────────────

def test_bridge_normalize():
    assert bridge.normalize_seg_map("0518, 512") == "518,512"
    assert bridge.normalize_seg_map("3-5") == "3,4,5"
    assert bridge.normalize_seg_map(None) == ""


def test_bridge_parse_and_join():
    raw = "\n".join([
        'TINFO:0,16,0,"00501.mpls"', 'TINFO:0,26,0,"511"',
        'TINFO:0,27,0,"t0.mkv"', 'TINFO:0,9,0,"0:41:57"',
        'TINFO:1,16,0,"00502.mpls"', 'TINFO:1,26,0,"512"',
        'TINFO:1,27,0,"t1.mkv"',
        'TINFO:2,16,0,"00999.mpls"', 'TINFO:2,27,0,"t2.mkv"',  # ohne Segment-Map
    ])
    titles = bridge.titles_from_raw(raw)
    cands = [{"playlist": "00501.mpls", "segment_map": "511"},
             {"playlist": "00502.mpls", "segment_map": "512"},
             {"playlist": "00503.mpls", "segment_map": "513"}]
    res = bridge.join(titles, cands)
    got = {j["playlist"]: j["mkv"] for j in res["joined"]}
    assert got == {"00501.mpls": "t0.mkv", "00502.mpls": "t1.mkv"}
    assert all(j["playlist_hint_agrees"] for j in res["joined"])
    # ohne TINFO 26 KEIN Join ueber die Playlist-Nummer (INV-7)
    assert any(u["out_name"] == "t2.mkv" for u in res["unjoined_titles"])
    assert [u["playlist"] for u in res["unjoined_candidates"]] == ["00503.mpls"]


def test_bridge_ambiguous():
    titles = [{"tid": 0, "out_name": "a.mkv", "seg_map": "511"},
              {"tid": 1, "out_name": "b.mkv", "seg_map": "511"}]
    cands = [{"playlist": "00501.mpls", "segment_map": "511"}]
    res = bridge.join(titles, cands)
    assert res["joined"] == []
    assert len(res["ambiguous"]) == 2
    assert {item["out_name"] for item in res["ambiguous"]} == {"a.mkv", "b.mkv"}


# ── verify_tmdb ───────────────────────────────────────────────────────────────

def test_expected_for_disc_windows():
    box, errs = manifest.load_boxset(
        _HERE.parents[0] / "config" / "boxsets"
        / "example_series_alpha.yaml")
    assert errs == []
    d1 = verify_tmdb.expected_for_disc(box, 1)
    assert d1["episodes"] == [1, 2, 3, 4] and d1["season"] == 1
    d2 = verify_tmdb.expected_for_disc(box, 2)             # letzte Disc, kein Total
    assert d2["count"] is None and d2["errors"]
    d2b = verify_tmdb.expected_for_disc(box, 2, season_total=14)
    assert d2b["episodes"] == list(range(5, 15))
    box["discs"][0]["episodes"] = [1, 4, 7, 9]             # explizite Liste gewinnt
    assert verify_tmdb.expected_for_disc(box, 1)["episodes"] == [1, 4, 7, 9]


def test_runtime_tolerance_pal():
    # PAL: ~4 % kuerzer ist im Fenster (±8 %), 15 % daneben ist es nicht
    assert verify_tmdb.runtime_compatible(2420, 2520)
    assert not verify_tmdb.runtime_compatible(2140, 2520)
    assert verify_tmdb.runtime_compatible(1234, None)      # kein Constraint


def test_fetch_expected_with_fake_http():
    def fake_get(url, params):
        if url.endswith("/tv/1437"):
            return {"original_language": "en"}
        return {"episodes": [{"episode_number": 1, "runtime": 42},
                             {"episode_number": 2, "runtime": 41}]}
    got = verify_tmdb.fetch_expected(1437, 1, "key", http_get=fake_get)
    assert got["count"] == 2 and got["runtimes_s"][1] == 2520
    assert got["original_language"] == "en" and got["errors"] == []


# ── content_id (MVP-Adapter, Contract §5) ─────────────────────────────────────

def test_content_id_never_guesses():
    anchor, reason = content_id.decide(
        [{"season": 1, "episode": 2, "confidence": 0.5}], threshold=0.85)
    assert anchor is None and reason == "no_identity_anchor"
    anchor, reason = content_id.decide([], threshold=0.85)
    assert anchor is None and reason == "no_identity_anchor"


def test_content_id_conflict_and_hit():
    ms = [{"season": 1, "episode": 2, "confidence": 0.9},
          {"season": 1, "episode": 3, "confidence": 0.91}]
    anchor, reason = content_id.decide(ms, threshold=0.85)
    assert anchor is None and reason == "conflicting_anchors"
    anchor, reason = content_id.decide(ms[:1], threshold=0.85)
    assert anchor == {"season": 1, "episode": 2, "confidence": 0.9,
                      "method": "content_id"}


def test_collect_anchors_with_json_matcher():
    m = content_id.matcher_from_json({"00501.mpls": [
        {"season": 1, "episode": 1, "confidence": 0.97, "method": "demo"}]})
    got = content_id.collect_anchors(["00501.mpls", "00502.mpls"], m)
    assert "00501.mpls" in got["anchors"]
    assert got["reasons"]["00502.mpls"] == "no_identity_anchor"


# ── identify: das Herzstueck ──────────────────────────────────────────────────

def test_identify_one_anchor_without_proof_confirms_only_itself():
    cands, mani = _candidates()
    with tempfile.TemporaryDirectory() as td:
        res = identify.run_identify(cands, mani, expected=_expected(),
                                    anchors=_ANCHOR, season=1, out_dir=td)
        assert res["ok"], res["errors"]
        ass = res["fusion"]["assignments"]
        assert ass[0]["status"] == "confirmed"
        assert ass[0]["hypothesis"] == {"season": 1, "episode": 1}
        assert res["fusion"]["shift"] is None
        for a in ass[1:]:
            assert a["status"] == "flagged"
            assert a["flag_reason"] == "unproven_relative_order"
            assert a["hypothesis"] is None
        assert len(res["review"]["flagged"]) == 3
        assert any("keine Propagation" in n for n in res["fusion"]["notes"])
        for f in ("identification.json", "review_manifest.json",
                  "disc_manifest.json"):
            assert (Path(td) / f).exists()


def test_identify_all_confirmed_via_independent_direct_anchors():
    cands, mani = _candidates()
    with tempfile.TemporaryDirectory() as td:
        res = identify.run_identify(cands, mani, expected=_expected(),
                                    anchors=_anchors_for_all(cands),
                                    season=1, out_dir=td)
        assert res["ok"], res["errors"]
        ass = res["fusion"]["assignments"]
        assert [a["status"] for a in ass] == ["confirmed"] * 4
        assert [a["hypothesis"]["episode"] for a in ass] == [1, 2, 3, 4]
        assert all(a["confidence"] == 0.97 for a in ass)
        assert all(a["sources_agree"] == ["content_id"] for a in ass)
        assert res["fusion"]["relative_proof"] is None
        assert res["fusion"]["shift"] is None
        assert res["review"]["flagged"] == []
        for f in ("identification.json", "review_manifest.json",
                  "disc_manifest.json"):
            assert (Path(td) / f).exists()
        data, errs = manifest.load_disc_manifest(Path(td) / "disc_manifest.json")
        assert errs == []
        assert all(e["status"] == "confirmed" for e in data["episodes"])


def test_identify_caller_claimed_relative_proof_never_propagates():
    cands, mani = _candidates()
    invalid = (
        _claimed_relative_proof(cands),
        True,
        {"validated": True, "order": ["00501.mpls"], "source": "play_all"},
        {"validated": True,
         "order": list(reversed(_claimed_relative_proof(cands)["order"])),
         "source": "play_all"},
        {"validated": True, "order": _claimed_relative_proof(cands)["order"]},
        {"validated": True, "order": {"kein": "array"}, "source": "play_all"},
    )
    for proof in invalid:
        res = identify.run_identify(cands, mani, expected=_expected(),
                                    anchors=_ANCHOR, season=1,
                                    relative_proof=proof)
        assert res["fusion"]["relative_proof"] is None
        ass = res["fusion"]["assignments"]
        assert ass[0]["status"] == "confirmed"
        assert all(a["flag_reason"] == "unproven_relative_order"
                   for a in ass[1:])


def test_identify_rejects_episode_zero_anchor():
    cands, mani = _candidates()
    bad = {"00501.mpls": {"season": 1, "episode": 0,
                           "confidence": 0.99, "method": "content_id"}}
    res = identify.run_identify(cands, mani, expected=_expected(),
                                anchors=bad, season=1)
    assert all(a["status"] == "flagged"
               for a in res["fusion"]["assignments"])
    assert all(a["flag_reason"] == "conflicting_anchors"
               for a in res["fusion"]["assignments"])


def test_identify_rejects_zero_and_below_threshold_confidence():
    cands, mani = _candidates()
    for confidence in (0.0, 0.1,
                       identify.CONTENT_ID_THRESHOLD - 0.01,
                       float("nan"), float("inf")):
        bad = {"00501.mpls": {"season": 1, "episode": 1,
                               "confidence": confidence,
                               "method": "content_id"}}
        res = identify.run_identify(cands, mani, expected=_expected(),
                                    anchors=bad, season=1)
        assert not any(a["status"] == "confirmed"
                       for a in res["fusion"]["assignments"])
        assert all(a["flag_reason"] == "conflicting_anchors"
                   for a in res["fusion"]["assignments"])


def test_identify_public_api_malformed_matrix_is_fail_closed():
    cands, mani = _candidates()

    malformed_candidates = (
        None, 0, 7, True, "kaputt", b"kaputt", [], (), object(),
        _ExplodingMapping(), _ExplodingValue(),
        {"episodes": 7}, {"episodes": [object()]},
        {"episodes": [{"playlist": "", "segment_map": "1"}]},
    )
    for bad in malformed_candidates:
        fusion = identify.fuse(bad, expected=_expected(),
                               anchors=_ANCHOR, season=1)
        assert fusion["input_errors"]
        assert not any(a["status"] == "confirmed"
                       for a in fusion["assignments"])
        result = identify.run_identify(bad, mani, expected=_expected(),
                                       anchors=_ANCHOR, season=1)
        assert result["ok"] is False and result["errors"]

    malformed_expected = (
        0, 7, True, "kaputt", b"kaputt", [], (), object(),
        _ExplodingMapping(), _ExplodingValue(),
        {"episodes": 7}, {"episodes": [1, 1], "count": 2},
        {"episodes": [1, 2], "count": 3},
        {"episodes": [1, 2], "count": 2, "runtimes_s": []},
    )
    for bad in malformed_expected:
        fusion = identify.fuse(cands, expected=bad,
                               anchors=_ANCHOR, season=1)
        assert fusion["input_errors"]
        assert fusion["assignments"]
        assert all(a["status"] == "flagged" for a in fusion["assignments"])
        assert not any(a["hypothesis"] for a in fusion["assignments"])
        result = identify.run_identify(cands, mani, expected=bad,
                                       anchors=_ANCHOR, season=1)
        assert result["ok"] is False and result["errors"]

    malformed_bridge = (
        0, 7, True, "kaputt", b"kaputt", [], (), object(),
        _ExplodingMapping(), _ExplodingValue(),
        {"joined": 7}, {"joined": [object()]}, {"ambiguous": "kaputt"},
        {"joined": [{"playlist": "00501.mpls", "mkv": "x.mkv",
                     "segment_map": "999"}]},
    )
    for bad in malformed_bridge:
        fusion = identify.fuse(cands, expected=_expected(),
                               anchors=_anchors_for_all(cands), season=1,
                               bridge=bad)
        assert fusion["input_errors"]
        assert all(a["flag_reason"] == "ambiguous_bridge"
                   for a in fusion["assignments"])
        result = identify.run_identify(
            cands, mani, expected=_expected(),
            anchors=_anchors_for_all(cands), season=1, bridge=bad)
        assert result["ok"] is False and result["errors"]

    malformed_tolerance = (
        0, -0.01, 0.21, 7, True, "kaputt", b"kaputt", [], (),
        float("nan"), float("inf"), object(), _ExplodingValue(),
    )
    for bad in malformed_tolerance:
        fusion = identify.fuse(cands, expected=_expected(),
                               anchors=_anchors_for_all(cands), season=1,
                               pal_tolerance=bad)
        assert fusion["input_errors"]
        assert all(a["flag_reason"] == "runtime_mismatch"
                   for a in fusion["assignments"])
        result = identify.run_identify(
            cands, mani, expected=_expected(),
            anchors=_anchors_for_all(cands), season=1, pal_tolerance=bad)
        assert result["ok"] is False and result["errors"]

    # Auch ein kaputtes Manifest darf den öffentlichen Wrapper nicht sprengen.
    result = identify.run_identify(cands, object(), expected=_expected(),
                                   anchors=_ANCHOR, season=1)
    assert result["ok"] is False and result["errors"]
    assert result["written"] == []


def test_identify_no_anchor_flags_never_guesses():
    cands, mani = _candidates()
    res = identify.run_identify(cands, mani, expected=_expected(), anchors={},
                                season=1)
    ass = res["fusion"]["assignments"]
    assert all(a["status"] == "flagged" for a in ass)
    assert all(a["flag_reason"] == "no_identity_anchor" for a in ass)
    assert len(res["review"]["flagged"]) == 4


def test_identify_count_shortfall_beats_anchor():
    # INV-3: Fehlbestand => IMMER flagged, auch mit gutem Anker – nie 4/5 still.
    cands, mani = _candidates()
    res = identify.run_identify(cands, mani, expected=_expected(count=5),
                                anchors=_ANCHOR, season=1)
    ass = res["fusion"]["assignments"]
    assert all(a["flag_reason"] == "count_shortfall" for a in ass)
    assert not any(a["status"] == "confirmed" for a in ass)


def test_identify_conflicting_anchors():
    cands, mani = _candidates()
    anchors = dict(_ANCHOR)
    anchors["00502.mpls"] = {"season": 1, "episode": 1,
                             "confidence": 0.95, "method": "demo"}  # doppelte ID
    res = identify.run_identify(cands, mani, expected=_expected(),
                                anchors=anchors, season=1)
    ass = res["fusion"]["assignments"]
    assert all(a["flag_reason"] == "conflicting_anchors" for a in ass)


def test_identify_runtime_mismatch_flags():
    cands, mani = _candidates()
    exp = _expected()
    exp["runtimes_s"][2] = 3600                    # Folge 2: erwartet 60 min
    res = identify.run_identify(cands, mani, expected=exp,
                                anchors=_anchors_for_all(cands), season=1)
    by = {a["playlist"]: a for a in res["fusion"]["assignments"]}
    assert by["00502.mpls"]["status"] == "flagged"
    assert by["00502.mpls"]["flag_reason"] == "runtime_mismatch"
    assert by["00501.mpls"]["status"] == "confirmed"


def test_identify_bridge_required_for_confirm():
    cands, mani = _candidates()
    br = {"joined": [{"playlist": "00501.mpls", "mkv": "t0.mkv", "tid": 0,
                      "segment_map": "511", "playlist_hint_agrees": True}],
          "ambiguous": [], "unjoined_titles": [], "unjoined_candidates": []}
    res = identify.run_identify(cands, mani, expected=_expected(),
                                anchors=_anchors_for_all(cands),
                                season=1, bridge=br)
    by = {a["playlist"]: a for a in res["fusion"]["assignments"]}
    assert by["00501.mpls"]["status"] == "confirmed"
    assert by["00501.mpls"]["source_file"] == "t0.mkv"
    for pl in ("00502.mpls", "00503.mpls", "00504.mpls"):
        assert by[pl]["flag_reason"] == "ambiguous_bridge"       # INV-2


def test_bridge_join_cannot_override_same_map_marked_ambiguous():
    cands, mani = _candidates()
    bridge = {
        "joined": [{"playlist": "00501.mpls", "mkv": "WRONG.mkv",
                    "segment_map": "511"}],
        "ambiguous": [{"segment_map": "0511", "note": "Konflikt"}],
    }
    res = identify.run_identify(
        cands, mani, expected=_expected(),
        anchors=_anchors_for_all(cands), season=1, bridge=bridge)
    assert res["ok"] is False
    assert res["fusion"]["input_errors"]
    assert all(a["status"] == "flagged"
               and a["flag_reason"] == "ambiguous_bridge"
               and a["source_file"] is None
               for a in res["fusion"]["assignments"])


def test_bridge_duplicates_are_checked_after_trimming_and_casefolding():
    cands, mani = _candidates()
    bridge = {
        "joined": [
            {"playlist": "00501.mpls", "mkv": "Same.mkv",
             "segment_map": "511"},
            {"playlist": " 00501.MPLS ", "mkv": " same.MKV ",
             "segment_map": "512"},
        ],
        "ambiguous": [],
    }
    fusion = identify.fuse(
        cands, expected=_expected(), anchors=_anchors_for_all(cands),
        season=1, bridge=bridge)
    assert fusion["input_errors"]
    assert all(a["flag_reason"] == "ambiguous_bridge"
               for a in fusion["assignments"])


def test_cache_entry_only_when_all_confirmed():
    cands, mani = _candidates()
    ok = identify.run_identify(cands, mani, expected=_expected(),
                               anchors=_anchors_for_all(cands), season=1)
    entry = identify.build_cache_entry(cands, ok["fusion"],
                                       "opensubtitles", "tmdb:999:s1")
    assert entry is not None
    allowed, why = manifest.cache_write_allowed(entry)
    assert allowed, why
    flagged = identify.run_identify(cands, mani, expected=_expected(),
                                    anchors={}, season=1)
    assert identify.build_cache_entry(cands, flagged["fusion"],
                                      "opensubtitles", "x") is None   # INV-5


# ── name: FileBot nur fuer confirmed + Bruecke ────────────────────────────────

def test_name_plan_only_confirmed_and_bridged():
    cands, mani = _candidates()
    br = {"joined": [{"playlist": "00501.mpls", "mkv": "t0.mkv", "tid": 0,
                      "segment_map": "511", "playlist_hint_agrees": True}],
          "ambiguous": [], "unjoined_titles": [], "unjoined_candidates": []}
    res = identify.run_identify(cands, mani, expected=_expected(),
                                anchors=_anchors_for_all(cands),
                                season=1, bridge=br)
    plan = name_mod.build_plan(res["manifest"], "Testserie", source_dir="X:/rips")
    assert len(plan["items"]) == 1                              # nur 00501
    it = plan["items"][0]
    assert it["target_name"] == "Testserie - S01E01.mkv"
    assert it["source_file"] == "t0.mkv"                        # via Bruecke (INV-2)
    assert len(plan["skipped"]) == 3
    cmd = name_mod.filebot_cmd(plan["items"], "Testserie")
    assert cmd and "--action" in cmd and cmd[cmd.index("--action") + 1] == "test"
    # flagged/rejected: kein Plan-Eintrag => FileBot wird nie dafuer aufgerufen
    flagged = identify.run_identify(cands, mani, expected=_expected(),
                                    anchors={}, season=1)
    plan2 = name_mod.build_plan(flagged["manifest"], "Testserie")
    assert plan2["items"] == []
    assert name_mod.filebot_cmd(plan2["items"], "Testserie") is None
    with tempfile.TemporaryDirectory() as td:
        written = name_mod.save_plan(plan, td, series="Testserie")
        assert len(written) == 2
        txt = (Path(td) / "rename_preview.txt").read_text(encoding="utf-8")
        assert "S01E01" in txt and "ÜBERSPRUNGEN" in txt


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
