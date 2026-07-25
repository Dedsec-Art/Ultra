# core/bridge.py  –  Playlist↔MKV-Brücke über die Segment-Map (M2, Phase 1b)
#
# INV-2: Keine Datei wird umbenannt/verschoben/gelöscht, deren MKV nicht über
# die Segment-Map mit einem analysierten Playlist-Kandidaten verbunden ist.
# INV-7: Join-Schlüssel ist die Segment-Map (TINFO 26), NIE die rohe
# Playlist-Nummer (TINFO 16) – die lügt unter Obfuskation. TINFO 16/27
# (Quell-Playlist / Ausgabedatei) dienen nur als Kreuz-Check und Anzeige.
# Kein eindeutiger Join -> ambiguous (identify flaggt: ambiguous_bridge).
import json
from pathlib import Path

try:                                  # als Paket importiert (ripper_py.core.bridge)
    from . import parser as _parser
    from . import manifest as _manifest
except ImportError:                   # standalone (Verzeichnis 'core' auf sys.path)
    import parser as _parser
    import manifest as _manifest


def normalize_seg_map(value):
    """Kanonisiert eine Segment-Map: "0518, 512" -> "518,512"; Bereiche wie
    "3-5" werden expandiert ("3,4,5"). Leer/unlesbar -> "". Wirft nie."""
    parts = []
    try:
        for tok in str(value or "").replace(";", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            if "-" in tok:
                a, _, b = tok.partition("-")
                if a.strip().isdigit() and b.strip().isdigit():
                    lo, hi = int(a), int(b)
                    if 0 <= hi - lo <= 2000:
                        parts += [str(x) for x in range(lo, hi + 1)]
                        continue
            parts.append(str(int(tok)) if tok.isdigit() else tok)
    except Exception:
        return ""
    return ",".join(parts)


def titles_from_raw(raw_info):
    """MakeMKV-`-r info`-Rohtext -> Titel-Liste für den Join. Nutzt den
    bestehenden Parser (core/parser.py, TINFO 16/25/26/27)."""
    titles, _drives, _name = _parser.parse_scan_output(raw_info or "")
    out = []
    for t in titles.values():
        out.append({
            "tid": t.tid,
            "out_name": t.out_name,
            "playlist_hint": ("%05d.mpls" % t.mpls_nr) if t.has_mpls else "",
            "seg_map": normalize_seg_map(getattr(t, "seg_map", "")),
            "duration_s": t.duration_secs,
            "chapters": t.chapters,
            "size_bytes": t.size_bytes,
        })
    return out


def join(titles, candidates):
    """Join MKV-Titel <-> Playlist-Kandidaten über die Segment-Map.

    titles     : Liste aus `titles_from_raw` (oder gleichgeformte Dicts).
    candidates : Episoden-Kandidaten aus analyze (mit playlist + segment_map).

    -> {"joined": [{playlist, mkv, tid, segment_map, playlist_hint_agrees}],
        "ambiguous": [...], "unjoined_titles": [...], "unjoined_candidates": [...]}
    Pure. Wirft nie."""
    res = {"joined": [], "ambiguous": [],
           "unjoined_titles": [], "unjoined_candidates": []}
    try:
        if (isinstance(titles, (str, bytes, bytearray, dict))
                or isinstance(candidates, (str, bytes, bytearray, dict))):
            return res
        title_rows = list(titles or [])
        candidate_rows = list(candidates or [])
        if (any(not isinstance(t, dict) for t in title_rows)
                or any(not isinstance(c, dict) for c in candidate_rows)):
            return res
        cands = [dict(c) for c in candidate_rows]
        rows = [dict(t) for t in title_rows]

        by_map = {}
        playlist_count = {}
        for c in cands:
            key = normalize_seg_map(c.get("segment_map"))
            by_map.setdefault(key, []).append(c)
            playlist = c.get("playlist")
            playlist_count[playlist] = playlist_count.get(playlist, 0) + 1

        title_map_count = {}
        out_name_count = {}
        tid_count = {}
        for t in rows:
            key = normalize_seg_map(t.get("seg_map"))
            if key:
                title_map_count[key] = title_map_count.get(key, 0) + 1
            out_name = str(t.get("out_name") or "")
            if out_name:
                out_name_count[out_name] = out_name_count.get(out_name, 0) + 1
            tid = t.get("tid")
            if tid is not None:
                tid_count[tid] = tid_count.get(tid, 0) + 1

        for t in rows:
            key = normalize_seg_map(t.get("seg_map"))
            base = {"tid": t.get("tid"), "out_name": t.get("out_name")}
            if not key:
                # Ohne Segment-Map KEIN Join ueber Playlist-Nummern (INV-7).
                res["unjoined_titles"].append(
                    dict(base, note="keine Segment-Map (TINFO 26)"))
                continue
            matches = by_map.get(key, [])
            if not matches:
                res["unjoined_titles"].append(
                    dict(base, note="Segment-Map ohne Kandidaten: %s" % key))
                continue
            candidate = matches[0] if len(matches) == 1 else None
            duplicate_identity = bool(
                title_map_count.get(key, 0) != 1
                or (str(t.get("out_name") or "") and
                    out_name_count.get(str(t.get("out_name") or ""), 0) != 1)
                or (t.get("tid") is not None and
                    tid_count.get(t.get("tid"), 0) != 1))
            duplicate_candidate = bool(
                candidate is None
                or playlist_count.get(candidate.get("playlist"), 0) != 1)
            if duplicate_identity or duplicate_candidate:
                note = ("mehrere Kandidaten/Playlist-Dubletten"
                        if duplicate_candidate else
                        "Segment-Map oder MKV-Identitaet doppelt beansprucht")
                res["ambiguous"].append(
                    dict(base, segment_map=key, note=note))
                continue

            hint = str(t.get("playlist_hint") or "")
            res["joined"].append({
                "playlist": candidate.get("playlist"),
                "mkv": t.get("out_name"),
                "tid": t.get("tid"),
                "segment_map": key,
                # Kreuz-Check (nur Log, entscheidet nichts – INV-7):
                "playlist_hint_agrees": (
                    hint == "" or hint == candidate.get("playlist")),
            })

        joined_pl = {j["playlist"] for j in res["joined"]}
        ambiguous_maps = {a["segment_map"] for a in res["ambiguous"]}
        for c in cands:
            if c.get("playlist") in joined_pl:
                continue
            key = normalize_seg_map(c.get("segment_map"))
            if key in ambiguous_maps:
                continue                   # bereits als mehrdeutig erfasst
            res["unjoined_candidates"].append(
                {"playlist": c.get("playlist"), "segment_map": key})
        return res
    except Exception:
        # Oeffentlicher Kernpfad: bei beliebigem Fremdinput keine Teilaussage.
        return {"joined": [], "ambiguous": [],
                "unjoined_titles": [], "unjoined_candidates": []}


def save_bridge(bridge_result, out_dir):
    """Artefakt `mkv_bridge.json` (Contract §2). -> Pfad oder None."""
    try:
        p = Path(out_dir) / "mkv_bridge.json"
        _manifest.atomic_write_text(
            p, json.dumps(bridge_result, ensure_ascii=False, indent=2))
        return str(p)
    except Exception:
        return None
