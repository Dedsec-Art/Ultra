# core/analyze.py  –  Struktur-Analyse: BDMV -> Episoden-Kandidaten (M1, Phase 1a)
#
# Contract Phase 1a: BDMV lesen; MPLS parsen (Clips + Laufzeit + Kapitel);
# Kandidaten per Dauer-Prior bilden; Duplikate nach Clip-Sequenz aussondern
# (kleinste .mpls gewinnt, Contract §1: duplicate_candidate); Play-All erkennen
# (core/segments.py) und als Ordnungsquelle BEHALTEN (structural_playlist);
# Segment-Maps für Brücke/Cache ausgeben (INV-7).
#
# Bewusst NICHT hier: Rip, Content-ID, Verifikation, Benennung, Menü-RE,
# Fake-Playlist-Filter (Contract Phase 1a "Do NOT build").
# Reihenfolge ist nur ORDNUNG, nie Identität (INV-1) – identify (M2) entscheidet.
import json
import struct
from pathlib import Path

try:                                  # als Paket importiert (ripper_py.core.analyze)
    from . import mpls as _mpls
    from . import segments as _segments
    from . import manifest as _manifest
except ImportError:                   # standalone (Verzeichnis 'core' auf sys.path)
    import mpls as _mpls
    import segments as _segments
    import manifest as _manifest

_TICKS = 45000.0                      # MPLS-Zeitstempel laufen mit 45 kHz

MIN_EPISODE_S = 20 * 60               # Dauer-Prior (Brief §7.2): darunter Extras/Loops
MAX_EPISODE_S = 120 * 60              # darüber: Play-All-Kandidat


# ── MPLS-Zeiten/Kapitel (ergänzt core/mpls.py, das nur Clips liest) ───────────

def playlist_times(path):
    """(duration_s, chapters) einer .mpls: Summe (OUT−IN) aller PlayItems in
    45-kHz-Ticks; Kapitel = PlayListMark-Einträge vom Typ 1. Wirft nie."""
    try:
        data = Path(path).read_bytes()
        if len(data) < 16:
            return 0.0, 0
        pl = struct.unpack_from(">I", data, 8)[0]
        mk = struct.unpack_from(">I", data, 12)[0]
        n_items = struct.unpack_from(">H", data, pl + 6)[0]
        dur = 0.0
        off = pl + 10
        for _ in range(n_items):
            if off + 2 > len(data):
                break
            ln = struct.unpack_from(">H", data, off)[0]
            if ln >= 20 and off + 2 + 20 <= len(data):
                t_in = struct.unpack_from(">I", data, off + 2 + 12)[0]
                t_out = struct.unpack_from(">I", data, off + 2 + 16)[0]
                if t_out > t_in:
                    dur += (t_out - t_in) / _TICKS
            off += 2 + ln
        chapters = 0
        if 0 < mk and mk + 6 <= len(data):
            n_marks = struct.unpack_from(">H", data, mk + 4)[0]
            e = mk + 6
            for _ in range(n_marks):
                if e + 14 > len(data):
                    break
                if data[e + 1] == 1:          # mark_type 1 = Kapitel-/Entry-Marke
                    chapters += 1
                e += 14
        return dur, chapters
    except Exception:
        return 0.0, 0


def segment_map(clips):
    """Kommagetrennte Clip-Nummern – Join- und Cache-Schlüssel (INV-7)."""
    parts = []
    for c in clips or []:
        s = str(c).strip()
        if not s:
            continue
        parts.append(str(int(s)) if s.isdigit() else s)
    return ",".join(parts)


# ── BDMV einlesen ─────────────────────────────────────────────────────────────

def find_playlist_dir(path):
    """Akzeptiert Laufwerk/Ordner (enthält BDMV), den BDMV-Ordner selbst oder
    direkt PLAYLIST. Liefert den PLAYLIST-Ordner mit .mpls-Dateien oder None."""
    try:
        p = Path(path)
    except Exception:
        return None
    for cand in (p / "BDMV" / "PLAYLIST", p / "PLAYLIST", p):
        try:
            if cand.is_dir() and any(cand.glob("*.mpls")):
                return cand
        except Exception:
            continue
    return None


def scan_bdmv(path):
    """Liest alle Playlists. -> (playlist_dir | None, Liste sortiert nach Stem):
    {stem, playlist, clips, items, duration_s, chapters, segment_map}"""
    pdir = find_playlist_dir(path)
    if pdir is None:
        return None, []
    out = []
    for f in sorted(pdir.glob("*.mpls"), key=lambda x: x.name):
        info = _mpls.parse_mpls_file(f)
        clips = [c for c in (info.get("clips") or []) if str(c).strip()]
        dur, chapters = playlist_times(f)
        out.append({
            "stem": f.stem,
            "playlist": f.name,
            "clips": clips,
            "items": int(info.get("items", len(clips)) or 0),
            "duration_s": round(dur, 1),
            "chapters": chapters,
            "segment_map": segment_map(clips),
        })
    return pdir, out


# ── Kandidaten bilden (Dauer-Prior + Dedup + Play-All) ────────────────────────

def _stem_key(p):
    s = p["stem"]
    return (0, int(s)) if s.isdigit() else (1, s)


def build_candidates(playlists, min_episode_s=MIN_EPISODE_S,
                     max_episode_s=MAX_EPISODE_S, expected_count=None):
    """Bildet Episoden-/Play-All-Kandidaten. Pure. Wirft nie.

    rejected-Gründe (Contract §1): duplicate_candidate (gleiche Clip-Sequenz,
    kleinste .mpls bleibt), runtime_outside_episode_window (Loops/Extras),
    structural_playlist (Play-All: raus aus der Benennung, drin als Ordnungsquelle),
    non_episode_extra (Playlist ohne PlayItems)."""
    result = {"episodes": [], "play_all": [], "rejected": [],
              "order": [], "order_method": None, "order_confidence": None,
              "needs_split": False, "notes": []}

    pls = []
    for p in (playlists or []):
        if p.get("clips"):
            pls.append(dict(p))
        else:
            result["rejected"].append({"playlist": p.get("playlist"),
                                       "reason": "non_episode_extra",
                                       "note": "keine PlayItems"})

    # 1) Dedup nach exakter Clip-Sequenz – kleinste .mpls gewinnt (Brief §7.2)
    groups = {}
    for p in pls:
        groups.setdefault(tuple(p["clips"]), []).append(p)
    kept = []
    for grp in groups.values():
        grp.sort(key=_stem_key)
        kept.append(grp[0])
        for dup in grp[1:]:
            result["rejected"].append({"playlist": dup["playlist"],
                                       "reason": "duplicate_candidate",
                                       "kept": grp[0]["playlist"]})
    kept.sort(key=_stem_key)

    # 2) Play-All: Segment-Analyse (meiste Clips) + Dauer-Schwelle
    seg = _segments.analyze(
        [{"stem": p["stem"], "clips": p["clips"], "items": p["items"]}
         for p in kept],
        expected_count=expected_count)
    play_all_stems = set()
    if seg.get("play_all"):
        play_all_stems.add(seg["play_all"])
    for p in kept:
        if max_episode_s and p["duration_s"] > max_episode_s:
            play_all_stems.add(p["stem"])

    # 3) Dauer-Prior für den Rest
    for p in kept:
        if p["stem"] in play_all_stems:
            result["play_all"].append(p)
            result["rejected"].append({"playlist": p["playlist"],
                                       "reason": "structural_playlist",
                                       "note": "Play-All – bleibt Ordnungsquelle"})
        elif p["duration_s"] < min_episode_s:
            result["rejected"].append({"playlist": p["playlist"],
                                       "reason": "runtime_outside_episode_window",
                                       "duration_s": p["duration_s"]})
        else:
            result["episodes"].append(p)

    # 4) Reihenfolge-HYPOTHESE (nur Ordnung, nie Identität – INV-1)
    ep_stems = {p["stem"] for p in result["episodes"]}
    order = [s for s in (seg.get("order") or []) if s in ep_stems]
    order += [p["stem"] for p in result["episodes"] if p["stem"] not in order]
    result["order"] = order
    result["order_method"] = seg.get("method")
    result["order_confidence"] = seg.get("confidence")
    result["needs_split"] = bool(seg.get("needs_split"))
    result["notes"] = list(seg.get("notes") or [])
    by_stem = {p["stem"]: p for p in result["episodes"]}
    result["episodes"] = [by_stem[s] for s in order if s in by_stem]
    return result


# ── Artefakte (Contract §2) ───────────────────────────────────────────────────

def to_disc_manifest(cands, box_id, disc_id, disc_index=1,
                     total_discs=None, menu_type=None):
    """Disc-Manifest (Brief §6.2) aus den Kandidaten – Identifikation bleibt null,
    bis identify (M2) das Manifest fortschreibt. Pure."""
    m = _manifest.new_disc_manifest(box_id, disc_id, disc_index,
                                    total_discs=total_discs, menu_type=menu_type)
    for p in (cands or {}).get("episodes", []):
        m["episodes"].append(_manifest.new_episode_entry(
            p["playlist"], p["segment_map"],
            duration_s=p["duration_s"], chapters=p["chapters"], size_bytes=0))
    return m


def analyze_bdmv(path, box_id="unbenannt", disc_id=None, disc_index=1,
                 total_discs=None, expected_count=None, out_dir=None):
    """Komplette Phase-1a-Analyse eines BDMV. Wirft nie.

    Schreibt bei out_dir die Artefakte `disc_manifest.json` und
    `playlist_candidates.json` (Contract §2).
    -> {ok, playlist_dir, candidates, manifest, errors, written}"""
    res = {"ok": False, "playlist_dir": None, "candidates": None,
           "manifest": None, "errors": [], "written": []}
    pdir, pls = scan_bdmv(path)
    if pdir is None:
        res["errors"].append("Kein PLAYLIST-Ordner mit .mpls gefunden unter: %s" % path)
        return res
    res["playlist_dir"] = str(pdir)
    if not pls:
        res["errors"].append("Keine Playlists lesbar in: %s" % pdir)
        return res
    if disc_id is None:
        # Ordner über BDMV (Backup-/Laufwerksname) als Disc-Kennung
        disc_id = pdir.parent.parent.name or pdir.parent.name or "DISC"

    cands = build_candidates(pls, expected_count=expected_count)
    res["candidates"] = cands
    m = to_disc_manifest(cands, box_id, disc_id, disc_index, total_discs)
    res["manifest"] = m
    res["errors"] += _manifest.validate_disc_manifest(m)

    if out_dir and not res["errors"]:
        out = Path(out_dir)
        errs = _manifest.save_disc_manifest(m, out / "disc_manifest.json")
        res["errors"] += errs
        if not errs:
            res["written"].append(str(out / "disc_manifest.json"))
        try:
            _manifest.atomic_write_text(
                out / "playlist_candidates.json",
                json.dumps(cands, ensure_ascii=False, indent=2))
            res["written"].append(str(out / "playlist_candidates.json"))
        except Exception as e:
            res["errors"].append("playlist_candidates.json: %s" % e)

    res["ok"] = not res["errors"]
    return res
