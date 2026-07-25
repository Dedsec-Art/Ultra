#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer die Datenvertraege (core/manifest.py, Contract Phase 0).

Exit-Kriterium Contract Phase 0: Schemata validieren; ein Beispiel-boxset.yaml
und ein Beispiel-disc_manifest.json laufen als Round-Trip durch den Loader.
Dazu: Statusmodell-Vokabular (Contract §1), INV-5-Torwaechter fuer den Cache,
disc_orders.json-Migration als Hypothesen.

Ausfuehren (beide Wege funktionieren, pytest ist NICHT noetig):
    python tests/test_manifest.py        # eingebauter Runner
    pytest tests/test_manifest.py
"""
import json
import sys
import tempfile
from unittest import mock
from pathlib import Path

# Kern-Module direkt importierbar machen (keine relativen Importe noetig).
_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import manifest             # noqa: E402

_CONFIG = Path(__file__).resolve().parents[1] / "config"


# ── Boxset (Brief §6.1) ───────────────────────────────────────────────────────

def _sample_boxset():
    return {
        "series": "Example Series Alpha",
        "box_id": "example_series_alpha",
        "ordering_source": "disc", "total_discs": 4,
        "discs": [
            {"id": "EXAMPLE_ALPHA_D1", "disc_index": 1,
             "season": 1, "episode_offset": 1},
            {"id": "EXAMPLE_ALPHA_D2", "disc_index": 2,
             "season": 1, "episode_offset": 5},
        ],
    }


def test_boxset_sample_roundtrip():
    src = _CONFIG / "boxsets" / "example_series_alpha.yaml"
    data, errs = manifest.load_boxset(src)
    assert errs == [], errs
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "roundtrip.yaml"
        assert manifest.save_boxset(data, dst) == []
        again, errs2 = manifest.load_boxset(dst)
        assert errs2 == []
        assert again == data                       # Round-Trip verlustfrei


def test_boxset_validation_errors():
    assert manifest.validate_boxset("nix") != []
    b = _sample_boxset(); del b["series"]
    assert any("series" in e for e in manifest.validate_boxset(b))
    b = _sample_boxset(); b["ordering_source"] = "zufall"
    assert any("ordering_source" in e for e in manifest.validate_boxset(b))
    b = _sample_boxset(); del b["discs"][0]["episode_offset"]
    assert any("episode_offset" in e or "episodes" in e
               for e in manifest.validate_boxset(b))
    b = _sample_boxset(); b["discs"][1]["disc_index"] = 1     # doppelt
    assert any("doppelt" in e for e in manifest.validate_boxset(b))
    # Ungueltiges wird nicht geschrieben
    assert manifest.save_boxset({"series": "X"}, "sollte_nie_existieren.yaml") != []


def test_boxset_episodes_list():
    # Synthetischer Fall: Disc-Reihenfolge 1,4,7,9 bei Airdate-Zählung.
    b = _sample_boxset()
    b["ordering_source"] = "airdate"
    del b["discs"][0]["episode_offset"]
    b["discs"][0]["episodes"] = [1, 4, 7, 9]
    assert manifest.validate_boxset(b) == []
    b["discs"][0]["episodes"] = [1, 4, 4, 9]                   # Duplikat
    assert any("Duplikate" in e for e in manifest.validate_boxset(b))


# ── Disc-Manifest (Brief §6.2) ────────────────────────────────────────────────

def test_manifest_example_roundtrip():
    src = _CONFIG / "examples" / "disc_manifest.example.json"
    data, errs = manifest.load_disc_manifest(src)
    assert errs == [], errs
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "out" / "disc_manifest.json"          # legt Ordner selbst an
        assert manifest.save_disc_manifest(data, dst) == []
        again, errs2 = manifest.load_disc_manifest(dst)
        assert errs2 == []
        assert again == data


def test_new_manifest_skeleton_is_valid():
    m = manifest.new_disc_manifest(
        "example_series_alpha", "EXAMPLE_ALPHA_D1", 1,
                                   total_discs=4, span_hypothesis=[1, 4])
    e = manifest.new_episode_entry("00234.mpls", "518,512,514,510",
                                   duration_s=2517, chapters=6, size_bytes=123)
    m["episodes"].append(e)
    assert manifest.validate_disc_manifest(m) == []
    # analyze-Stand: Identifikations-Felder sind null (Lebenszyklus §6.2);
    # source_file (MKV) kommt erst mit rip/bridge
    assert e["status"] is None and e["hypothesis"] is None and e["confidence"] is None
    assert e["source_file"] is None


def test_manifest_status_rules():
    m = manifest.new_disc_manifest("b", "D1", 1)
    e = manifest.new_episode_entry("00001.mpls", "1,2")
    m["episodes"].append(e)

    e["status"] = "flagged"                                    # ohne Grund -> Fehler
    assert any("flag_reason" in x for x in manifest.validate_disc_manifest(m))
    e["flag_reason"] = "count_shortfall"                       # INV-3-Fall
    assert manifest.validate_disc_manifest(m) == []

    e["flag_reason"] = "unproven_relative_order"              # Anker ohne Kettenbeweis
    assert manifest.validate_disc_manifest(m) == []

    e["status"] = "confirmed"                                  # flag_reason haengt noch
    assert any("status != flagged" in x for x in manifest.validate_disc_manifest(m))
    e["flag_reason"] = None                                    # confirmed ohne Beleg
    assert any("hypothesis + confidence" in x
               for x in manifest.validate_disc_manifest(m))
    e["hypothesis"] = {"season": 1, "episode": 1}; e["confidence"] = 0.97
    assert manifest.validate_disc_manifest(m) == []

    e["status"] = "rejected"; e["reject_reason"] = "kaputt"    # unbekanntes Vokabular
    assert any("reject_reason" in x for x in manifest.validate_disc_manifest(m))
    e["reject_reason"] = "structural_playlist"                 # Play-All bleibt Artefakt
    e["hypothesis"] = None; e["confidence"] = None
    assert manifest.validate_disc_manifest(m) == []

    e["segment_map"] = "hallo,welt"                            # kein Clip-Nummern-Format
    assert any("segment_map" in x for x in manifest.validate_disc_manifest(m))


def test_status_vocabulary_matches_contract():
    # Schutz gegen Drift zwischen Code und Contract §1
    assert set(manifest.FLAG_REASONS) == {
        "no_identity_anchor", "conflicting_anchors", "count_shortfall",
        "runtime_mismatch", "ambiguous_bridge", "unproven_relative_order",
        "cross_disc_seam_uncertain",
        "arc_master_split_needed"}
    assert set(manifest.REJECT_REASONS) == {
        "duplicate_candidate", "non_episode_extra", "fake_playlist",
        "runtime_outside_episode_window", "structural_playlist"}


# ── Cache + INV-5-Torwaechter (Contract §3.3) ─────────────────────────────────

def _sample_cache_entry():
    return {
        "cache_key": {
            "playlist_segment_map_hash": "abc123",
            "playlist_count": 412,
            "episode_playlist_count": 4,
            "content_id_method": "opensubtitles",
            "content_id_value": "tmdb:1437:s1",
            "ordering_source": "disc",
        },
        "mapping": {
            "00234.mpls": {"episode": 1, "type": "episode"},
            "00800.mpls": {"type": "play_all"},
        },
        "verification_method": "content_id_opensubtitles",
    }


def test_cache_entry_valid_and_allowed():
    c = _sample_cache_entry()
    assert manifest.validate_cache_entry(c) == []
    ok, why = manifest.cache_write_allowed(c)
    assert ok, why


def test_cache_gate_blocks_structure_only():
    c = _sample_cache_entry()
    c["verification_method"] = "structure_consensus"           # Voting, kein Content-ID
    ok, why = manifest.cache_write_allowed(c)
    assert not ok and "INV-5" in why


def test_cache_entry_validation_errors():
    c = _sample_cache_entry()
    c["mapping"]["00234.mpls"] = {"type": "episode"}           # Episode ohne Nummer
    assert any("episode" in e for e in manifest.validate_cache_entry(c))
    c = _sample_cache_entry(); c["cache_key"]["ordering_source"] = "menu"
    assert any("ordering_source" in e for e in manifest.validate_cache_entry(c))
    c = _sample_cache_entry(); del c["cache_key"]["playlist_segment_map_hash"]
    assert any("segment_map_hash" in e for e in manifest.validate_cache_entry(c))
    ok, _ = manifest.cache_write_allowed({"quatsch": True})
    assert not ok


# ── Globale Einstellungen (Brief §6.3) ────────────────────────────────────────

def test_settings_sample_and_defaults():
    s, errs = manifest.load_settings(_CONFIG / "settings.yaml")
    assert errs == [], errs
    assert 0.0 < s["content_id_threshold"] <= 1.0
    assert 0.0 < s["pal_tolerance"] <= 0.2
    # fehlende Datei -> Defaults, kein Fehler
    s2, errs2 = manifest.load_settings(_CONFIG / "gibt_es_nicht.yaml")
    assert errs2 == [] and s2 == manifest.SETTINGS_DEFAULTS


def test_settings_bad_values_fall_back():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "settings.yaml"
        p.write_text("content_id_threshold: 7\npal_tolerance: 0.5\n", encoding="utf-8")
        s, errs = manifest.load_settings(p)
        assert len(errs) == 2
        assert s["content_id_threshold"] == manifest.SETTINGS_DEFAULTS["content_id_threshold"]
        assert s["pal_tolerance"] == manifest.SETTINGS_DEFAULTS["pal_tolerance"]


# ── INV-5-Migration: disc_orders.json -> Hypothesen ───────────────────────────

def test_disc_orders_migration_marks_hypotheses():
    legacy = {"sig_abc": [501, 504, 507], "sig_def": [1, 2]}
    h = manifest.disc_orders_to_hypotheses(legacy)
    assert set(h) == {"sig_abc", "sig_def"}
    for v in h.values():
        assert v["verified"] is False
        assert v["may_write_cache"] is False                   # INV-5 hart gesperrt
        assert v["source"] == "disc_orders_legacy"
    assert h["sig_abc"]["mpls_order"] == [501, 504, 507]
    # defensiv: Muell rein -> leer raus
    assert manifest.disc_orders_to_hypotheses("kaputt") == {}
    assert manifest.disc_orders_to_hypotheses({"x": "keine_liste"}) == {}


# -- Atomare Writes + Wirft-nie-Contract -----------------------------------

def test_atomic_write_uses_unique_tempfiles_and_returns_none():
    with tempfile.TemporaryDirectory() as td:
        target = Path(td) / "nested" / "data.json"
        created = []
        original = manifest.tempfile.mkstemp

        def tracked(*args, **kwargs):
            result = original(*args, **kwargs)
            created.append(result[1])
            return result

        with mock.patch.object(manifest.tempfile, "mkstemp", side_effect=tracked):
            assert manifest.atomic_write_text(target, "eins") is None
            assert manifest.atomic_write_text(target, "zwei") is None
        assert target.read_text(encoding="utf-8") == "zwei"
        assert len(created) == 2 and len(set(created)) == 2
        assert not list(target.parent.glob(target.name + ".*.tmp"))


def test_atomic_write_failure_preserves_old_file_and_cleans_temp():
    with tempfile.TemporaryDirectory() as td:
        target = Path(td) / "data.json"
        target.write_text("alt", encoding="utf-8")
        with mock.patch.object(manifest.os, "replace", side_effect=OSError("kaputt")):
            assert manifest.atomic_write_text(target, "neu") is None
        assert target.read_text(encoding="utf-8") == "alt"
        assert not list(target.parent.glob(target.name + ".*.tmp"))
        assert manifest.atomic_write_text("\0ungueltig", "x") is None


def test_save_functions_verify_silent_write_failure():
    boxset = _sample_boxset()
    disc = manifest.new_disc_manifest("box", "D1", 1)
    with tempfile.TemporaryDirectory() as td:
        box_path = Path(td) / "box.yaml"
        disc_path = Path(td) / "disc.json"
        with mock.patch.object(manifest, "_atomic_write_text", return_value=None):
            assert manifest.save_boxset(boxset, box_path) != []
            assert manifest.save_disc_manifest(disc, disc_path) != []
        assert not box_path.exists() and not disc_path.exists()

        # Auch eine schon vorhandene, inhaltlich identische Datei darf einen
        # stillen No-op nicht wie einen neuen atomaren Austausch aussehen lassen.
        disc_text = json.dumps(disc, ensure_ascii=False, indent=2)
        disc_path.write_text(disc_text, encoding="utf-8")
        with mock.patch.object(manifest, "_atomic_write_text", return_value=None):
            assert manifest.save_disc_manifest(disc, disc_path) != []


def test_manifest_public_functions_never_throw_on_malformed_inputs():
    class Exploding:
        def __str__(self):
            raise RuntimeError("boom")

        def __fspath__(self):
            raise RuntimeError("boom")

        def __bool__(self):
            raise RuntimeError("boom")

    bad = Exploding()
    calls = (
        lambda: manifest.atomic_write_text(bad, bad),
        lambda: manifest.validate_boxset(bad),
        lambda: manifest.load_boxset(bad),
        lambda: manifest.save_boxset(bad, bad),
        lambda: manifest.new_episode_entry(bad, bad, bad, bad, bad, bad),
        lambda: manifest.new_disc_manifest(bad, bad, bad, bad, bad, bad),
        lambda: manifest.validate_disc_manifest(bad),
        lambda: manifest.load_disc_manifest(bad),
        lambda: manifest.save_disc_manifest(bad, bad),
        lambda: manifest.validate_cache_entry(bad),
        lambda: manifest.cache_write_allowed(bad),
        lambda: manifest.load_settings(bad),
        lambda: manifest.disc_orders_to_hypotheses({bad: []}),
    )
    for call in calls:
        call()  # Der Test besteht, wenn keine Funktion die Ausnahme durchlaesst.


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
