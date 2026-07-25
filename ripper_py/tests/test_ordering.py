#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Regressions-Tests fuer die Episoden-Reihenfolge-Logik des Rippers.

Deckt die reinen (GUI-freien) Kernfunktionen ab:
  - ep_match._hungarian            (optimale Zuordnung vs. Brute-Force)
  - ep_match.reorder_by_runtime    (optimal / min_gap-Sicherung / bereits korrekt)
  - ep_match.runtime_fit_cost      (Laufzeit-Passung)
  - tmdb.flatten_episode_group     (DVD-Order flach + Laufzeit)
  - tmdb.fetch_dvd_order           (waehlt Typ-3-Gruppe; None ohne DVD)
  - bdmv_nav.read_index_title_order(index.bdmv Titel -> Playlist)
  - bdmv_nav.order_by_body_clip    (Body-Clip statt geteiltem OP/ED, Anime)
  - order_consensus.decide_consensus (Mehrheits-/Patt-Logik)

Ausfuehren (beide Wege funktionieren, pytest ist NICHT noetig):
    python tests/test_ordering.py        # eingebauter Runner
    pytest tests/test_ordering.py
"""
import os
import sys
import struct
import tempfile
from pathlib import Path

# Kern-Module direkt importierbar machen (keine relativen Importe noetig).
_CORE = Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(_CORE))

import ep_match            # noqa: E402
import bdmv_nav            # noqa: E402
import tmdb                # noqa: E402
import order_consensus     # noqa: E402


# ── Hilfen zum Bauen synthetischer Disc-Strukturen ────────────────────────────

class _T:
    """Minimaler TitleInfo-Ersatz fuer reorder_by_runtime."""
    def __init__(self, duration):
        self.duration = duration


def _index_title_entry(mobj_id):
    e = bytearray(12)
    e[0] = 0x40                                  # object_type = 1 (HDMV) in den 2 oberen Bits
    struct.pack_into(">H", e, 6, mobj_id)
    return bytes(e)


def _make_index_bdmv(mobj_ids):
    out = bytearray()
    out += b"INDX" + b"0200" + struct.pack(">I", 40) + struct.pack(">I", 0) + b"\x00" * 24
    out += struct.pack(">I", 0)                  # section_length
    out += _index_title_entry(0) + _index_title_entry(1)   # FirstPlayback, TopMenu
    out += struct.pack(">H", len(mobj_ids))      # num_titles
    for m in mobj_ids:
        out += _index_title_entry(m)
    return bytes(out)


def _movie_object_with_playpl(pl):
    cmd = bytearray(12)
    cmd[0] = 0x02                                # grp=0, sub_grp=2 (Play)
    cmd[1] = 0x00                                # op_code=0 (PlayPL)
    struct.pack_into(">I", cmd, 4, pl)           # operand1 = Playlist-Nr.
    return bytes([0, 0]) + struct.pack(">H", 1) + bytes(cmd)


def _make_movieobject_bdmv(playlists):
    out = bytearray()
    out += b"MOBJ" + b"0200" + struct.pack(">I", 0) + b"\x00" * 28
    out += struct.pack(">I", 0) + struct.pack(">I", 0) + struct.pack(">H", len(playlists))
    for pl in playlists:
        out += _movie_object_with_playpl(pl)
    return bytes(out)


def _make_mpls(clip_nums):
    """MPLS mit je PlayItem einem Clip (clip_nums: Liste 5-stelliger m2ts-Nummern)."""
    pls = bytearray()
    pls += b"\x00" * 6                           # pl_start .. +5
    pls += struct.pack(">H", len(clip_nums))     # +6: n_items
    pls += b"\x00\x00"                           # +8..9 -> Items beginnen bei pl_start+10
    for cnum in clip_nums:
        item = bytearray(22)
        item[0:5] = f"{cnum:05d}".encode("ascii")
        struct.pack_into(">I", item, 12, 0)      # in_time
        struct.pack_into(">I", item, 16, 1000)   # out_time
        pls += struct.pack(">H", len(item)) + bytes(item)
    head = b"MPLS" + b"0200" + struct.pack(">I", 40) + b"\x00" * 28   # pl_start = 40
    return bytes(head) + bytes(pls)


# ── Tests: ep_match ───────────────────────────────────────────────────────────

def test_hungarian_matches_bruteforce():
    import itertools, random
    random.seed(7)
    for _ in range(400):
        n = random.randint(1, 6)
        cost = [[random.randint(0, 99) for _ in range(n)] for _ in range(n)]
        a = ep_match._hungarian(cost)
        assert sorted(a) == list(range(n))
        got = sum(cost[i][a[i]] for i in range(n))
        best = min(sum(cost[i][p[i]] for i in range(n))
                   for p in itertools.permutations(range(n)))
        assert got == best


def test_reorder_runtime_optimal():
    # Disc-Titel 650/750/600 s; Episoden 1:600 2:700 3:800 -> optimal [3,1,2]
    titles = {1: _T("0:10:50"), 2: _T("0:12:30"), 3: _T("0:10:00")}
    new, _ = ep_match.reorder_by_runtime([1, 2, 3], titles, {1: 600, 2: 700, 3: 800}, 1)
    assert new == [3, 1, 2]


def test_reorder_runtime_mingap_skip():
    titles = {1: _T("0:10:10"), 2: _T("0:10:00")}
    new, _ = ep_match.reorder_by_runtime([1, 2], titles, {1: 600, 2: 650}, 1)
    assert new is None          # Abstand < 90 s -> keine Umsortierung


def test_reorder_runtime_global_tie_is_not_guessed():
    # Referenzen sind unterscheidbar, beide Disc-Titel liegen aber exakt in der
    # Mitte. Beide Bijektionen kosten gleich viel: keine Identitaet ableitbar.
    titles = {1: _T("0:10:50"), 2: _T("0:10:50")}
    new, log = ep_match.reorder_by_runtime(
        [1, 2], titles, {1: 600, 2: 700}, 1)
    assert new is None
    assert any("nicht eindeutig" in line for line in log)


def test_reorder_runtime_rejects_implausible_unique_fit():
    # Eindeutig optimal (10 s -> 1200 s, 1300 s -> 1400 s), aber die erste
    # Paarung ist inhaltlich offensichtlich unplausibel. Zwei Laufzeiten
    # unterhalb beider Referenzen waeren bei absoluter Distanz dagegen ein
    # mathematischer Gleichstand und prueften nur die Tie-Wache.
    titles = {1: _T("0:00:10"), 2: _T("0:21:40")}
    new, log = ep_match.reorder_by_runtime(
        [1, 2], titles, {1: 1200, 2: 1400}, 1)
    assert new is None
    assert any("nicht belastbar" in line for line in log)


def test_reorder_runtime_rejects_invalid_or_duplicate_inputs():
    titles = {1: _T("0:10:00"), 2: _T("0:11:40")}
    assert ep_match.reorder_by_runtime(
        [1, 1], titles, {1: 600, 2: 700}, 1)[0] is None
    assert ep_match.reorder_by_runtime(
        [1, 2], titles, {1: True, 2: 700}, 1)[0] is None
    assert ep_match.reorder_by_runtime(
        [1, 2], {1: _T("kaputt"), 2: titles[2]},
        {1: 600, 2: 700}, 1)[0] is None


def test_reorder_runtime_already_correct():
    titles = {1: _T("0:10:00"), 2: _T("0:11:40"), 3: _T("0:13:20")}
    new, _ = ep_match.reorder_by_runtime([1, 2, 3], titles, {1: 600, 2: 700, 3: 800}, 1)
    assert new == [1, 2, 3]


def test_runtime_fit_cost():
    assert ep_match.runtime_fit_cost([600, 700], [610, 690]) == 20
    assert ep_match.runtime_fit_cost([600], [600, 700]) is None    # ungleiche Anzahl
    # bessere Passung -> kleinere Kosten
    durs = [1380, 1440, 1260]
    aired = [1380, 1440, 1260]
    dvd   = [600, 600, 600]
    assert ep_match.runtime_fit_cost(durs, aired) < ep_match.runtime_fit_cost(durs, dvd)


# ── Tests: tmdb (DVD-Order) ───────────────────────────────────────────────────

def test_flatten_episode_group():
    detail = {"groups": [
        {"order": 1, "episodes": [
            {"order": 0, "name": "A", "season_number": 1, "episode_number": 1, "runtime": 24},
            {"order": 1, "name": "B", "season_number": 1, "episode_number": 3}]},
        {"order": 0, "episodes": [
            {"order": 0, "name": "C", "season_number": 1, "episode_number": 2, "runtime": 25}]},
    ]}
    flat = tmdb.flatten_episode_group(detail)
    assert [(e["seq"], e["name"], e["runtime_secs"]) for e in flat] == \
           [(1, "C", 1500), (2, "A", 1440), (3, "B", None)]
    assert tmdb.flatten_episode_group(None) == []


def test_fetch_dvd_order_picks_dvd(monkeypatch=None):
    groups = [{"id": "g1", "type": 1, "episode_count": 10},
              {"id": "g2", "type": 3, "episode_count": 12}]   # Typ 3 = DVD
    detail = {"groups": [{"order": 0, "episodes": [
        {"order": 0, "name": "Pilot", "season_number": 1, "episode_number": 1, "runtime": 44}]}]}
    orig_g, orig_d = tmdb.get_episode_groups, tmdb.get_episode_group
    try:
        tmdb.get_episode_groups = lambda k, t: groups
        tmdb.get_episode_group = lambda k, gid: (detail if gid == "g2" else None)
        out = tmdb.fetch_dvd_order("KEY", 1)
        assert out and out[0]["name"] == "Pilot" and out[0]["runtime_secs"] == 2640
        tmdb.get_episode_groups = lambda k, t: [{"id": "g1", "type": 1, "episode_count": 10}]
        assert tmdb.fetch_dvd_order("KEY", 1) is None     # keine DVD-Gruppe
    finally:
        tmdb.get_episode_groups, tmdb.get_episode_group = orig_g, orig_d


# ── Tests: bdmv_nav ───────────────────────────────────────────────────────────

def test_read_index_title_order(tmp_path=None):
    d = Path(tempfile.mkdtemp())
    (d / "BDMV").mkdir()
    (d / "BDMV" / "index.bdmv").write_bytes(_make_index_bdmv([2, 3, 4]))
    (d / "BDMV" / "MovieObject.bdmv").write_bytes(
        _make_movieobject_bdmv([99, 98, 61, 52, 53]))   # Objekte 0..4
    # Titel 0->obj2->61, Titel 1->obj3->52, Titel 2->obj4->53
    assert bdmv_nav.read_index_title_order(str(d)) == [61, 52, 53]


def test_order_by_body_clip():
    d = Path(tempfile.mkdtemp())
    pl = d / "BDMV" / "PLAYLIST"
    pl.mkdir(parents=True)
    # alle Folgen teilen OP(1) + ED(99); eindeutiger Body je Folge
    (pl / "00052.mpls").write_bytes(_make_mpls([1, 30, 99]))
    (pl / "00053.mpls").write_bytes(_make_mpls([1, 10, 99]))
    (pl / "00061.mpls").write_bytes(_make_mpls([1, 20, 99]))
    # Body: 52->30, 53->10, 61->20 -> sortiert [53(10), 61(20), 52(30)]
    assert bdmv_nav.order_by_body_clip(str(d), [52, 53, 61]) == [53, 61, 52]


def test_parse_mpls_roundtrip():
    d = Path(tempfile.mkdtemp())
    f = d / "00001.mpls"
    f.write_bytes(_make_mpls([7, 8, 9]))
    clips, _dur = bdmv_nav.parse_mpls(f)
    assert clips == [7, 8, 9]


# ── Tests: order_consensus ────────────────────────────────────────────────────

def test_consensus_decisions():
    A, B, C = (61, 52, 53), (52, 61, 53), (53, 52, 61)
    # 3 stimmen ueberein, current passt
    r = order_consensus.decide_consensus({"Play-All": A, "Clip": A, "bdpl": A}, A)
    assert r["confidence"] == "bestaetigt" and r["matches_current"] is True
    # 2 von 3 gleich -> bestaetigt
    r = order_consensus.decide_consensus({"Play-All": A, "Clip": A, "Menü": B}, A)
    assert r["confidence"] == "bestaetigt" and r["best_order"] == A
    # 2 gleich, current weicht ab -> bestaetigt, matches_current False
    r = order_consensus.decide_consensus({"Play-All": A, "Clip": A}, B)
    assert r["confidence"] == "bestaetigt" and r["matches_current"] is False
    # 2:2-Patt -> unsicher
    r = order_consensus.decide_consensus({"Play-All": A, "Clip": A, "Menü": B, "bdpl": B}, A)
    assert r["confidence"] == "unsicher"
    # alle verschieden -> unsicher
    r = order_consensus.decide_consensus({"Play-All": A, "Clip": B, "Menü": C}, A)
    assert r["confidence"] == "unsicher"
    # nur eine Methode -> ungeprueft
    r = order_consensus.decide_consensus({"Clip": A}, A)
    assert r["confidence"] == "ungeprueft"
    # keine Methode -> ungeprueft
    assert order_consensus.decide_consensus({}, A)["confidence"] == "ungeprueft"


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
