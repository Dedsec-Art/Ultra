# core/identify.py  –  Herzstück: Fusion + Flagging + Statusvergabe (M2, Phase 1b)
#
# Brief §7.3 / Contract §1+§4: lexikografische Fusion (schwache Signale
# überstimmen NIE starke, INV-4), Identitäts-Anker gelten ausschließlich für
# ihre eigene Playlist. Eine vom Aufrufer behauptete Relativordnung ist kein
# Ground-Truth-Beweis und darf niemals andere Episoden benennen,
# Vollständigkeits-Klausel (gefunden < erwartet => IMMER flagged:
# count_shortfall, nie confirmed – INV-3), Brücken-Pflicht (INV-2).
# Oberste Regel: NIE still raten – flaggen (INV-0).
#
# confirmed nur wenn ALLE gelten: Identitäts-Anker vorhanden; Anzahl
# vollständig; Laufzeit in PAL-Toleranz; (falls MKVs da) Brücke eindeutig;
# kein widersprechendes stärkeres Signal.
import json
import math
from collections.abc import Mapping
from pathlib import Path

try:                                  # als Paket importiert
    from . import manifest as _manifest
    from . import verify_tmdb as _verify
    from . import analyze as _analyze
except ImportError:                   # standalone ('core' auf sys.path)
    import manifest as _manifest
    import verify_tmdb as _verify
    import analyze as _analyze

CONTENT_ID_THRESHOLD = _manifest.SETTINGS_DEFAULTS["content_id_threshold"]


def _normalise_segment_map(value):
    """Kanonische numerische Segment-Map oder None. Wirft nie."""
    try:
        if not isinstance(value, str) or not value.strip():
            return None
        parts = [part.strip() for part in value.split(",")]
        if not parts or any(not part.isdigit() for part in parts):
            return None
        return ",".join(str(int(part)) for part in parts)
    except Exception:
        return None


def _flag_all(assignments, reason, note, notes):
    for a in assignments:
        a["status"] = _manifest.STATUS_FLAGGED
        a["flag_reason"] = reason
    if note:
        notes.append(note)


def _exact_int(value):
    """Ganzzahl ohne bool/lossy float conversion, sonst None. Wirft nie."""
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            text = value.strip()
            if not text or any(ch not in "+-0123456789" for ch in text):
                return None
            return int(text)
        return None
    except Exception:
        return None


def _validated_relative_proof(relative_proof, assignments):
    """Reservierter API-Hook für einen künftig intern nachprüfbaren Beweis.

    Ein vom Aufrufer geliefertes Dict kann seine eigene Vertrauenswürdigkeit
    nicht attestieren. Solange kein Produzent die Reihenfolge direkt aus
    unverfälschten Disc-Artefakten nachprüft und als internen Typ übergibt,
    wird deshalb ausnahmslos ``None`` geliefert. Die Parameter bleiben nur
    für API-Kompatibilität bestehen. Wirft nie.
    """
    return None


def _normalise_anchor(anchor):
    """Kanonischer Content-ID-Anker oder None. Wirft nie."""
    try:
        if not isinstance(anchor, dict):
            return None
        season = anchor.get("season")
        episode = anchor.get("episode")
        confidence = anchor.get("confidence")
        if (isinstance(season, bool) or isinstance(episode, bool)
                or isinstance(confidence, bool)):
            return None
        season = _exact_int(season)
        episode = _exact_int(episode)
        confidence = float(confidence)
        if (season is None or episode is None or season < 0 or episode <= 0
                or not math.isfinite(confidence)
                or not CONTENT_ID_THRESHOLD <= confidence <= 1.0):
            return None
        return {"season": season, "episode": episode,
                "confidence": confidence,
                "method": str(anchor.get("method") or "content_id")}
    except Exception:
        return None


def _normalise_candidates(candidates):
    """Kanonische Episoden-Kandidaten plus Eingabefehler. Wirft nie."""
    errors = []
    try:
        if candidates is None:
            return [], ["Kandidaten fehlen."]
        if not isinstance(candidates, Mapping):
            return [], ["Kandidaten müssen ein Mapping/Objekt sein."]
        raw_chain = candidates.get("episodes")
        if raw_chain is None:
            return [], []
        if isinstance(raw_chain, (str, bytes, bytearray, Mapping)):
            return [], ["Kandidaten.episodes muss eine Liste sein."]
        raw_chain = list(raw_chain)
    except Exception:
        return [], ["Kandidaten konnten nicht gelesen werden."]

    chain = []
    seen_playlists = set()
    for index, raw in enumerate(raw_chain):
        try:
            if not isinstance(raw, Mapping):
                raise ValueError
            playlist = raw.get("playlist")
            if not isinstance(playlist, str) or not playlist.strip():
                raise ValueError
            playlist = playlist.strip()
            if playlist in seen_playlists:
                errors.append("Kandidaten enthalten doppelte Playlist %s."
                              % playlist)
                continue
            segment_map = _normalise_segment_map(raw.get("segment_map"))
            if segment_map is None:
                raise ValueError
            duration = raw.get("duration_s")
            if duration is not None:
                if isinstance(duration, bool):
                    raise ValueError
                duration = float(duration)
                if not math.isfinite(duration) or duration < 0:
                    raise ValueError
            chapters = raw.get("chapters")
            if chapters is not None:
                chapters = _exact_int(chapters)
                if chapters is None or chapters < 0:
                    raise ValueError
            chain.append({
                "playlist": playlist,
                "segment_map": segment_map,
                "duration_s": duration,
                "chapters": chapters,
            })
            seen_playlists.add(playlist)
        except Exception:
            errors.append("Kandidat %d ist ungültig." % (index + 1))
    return chain, errors


def _normalise_expected(expected):
    """Kanonische Erwartungs-Constraints plus Eingabefehler. Wirft nie."""
    if expected is None:
        return {}, []
    try:
        if not isinstance(expected, Mapping):
            return {}, ["Erwartungsdaten müssen ein Mapping/Objekt sein."]

        raw_episodes = expected.get("episodes")
        episodes = []
        if raw_episodes is not None:
            if isinstance(raw_episodes, (str, bytes, bytearray, Mapping)):
                raise ValueError
            seen = set()
            for raw_episode in list(raw_episodes):
                if isinstance(raw_episode, bool):
                    raise ValueError
                episode = _exact_int(raw_episode)
                if episode is None:
                    raise ValueError
                if episode <= 0 or episode in seen:
                    raise ValueError
                episodes.append(episode)
                seen.add(episode)

        raw_count = expected.get("count")
        count = None
        if raw_count is not None:
            if isinstance(raw_count, bool):
                raise ValueError
            count = _exact_int(raw_count)
            if count is None:
                raise ValueError
            if count < 0 or (episodes and count != len(episodes)):
                raise ValueError

        raw_runtimes = expected.get("runtimes_s")
        runtimes = {}
        if raw_runtimes is not None:
            if not isinstance(raw_runtimes, Mapping):
                raise ValueError
            for raw_episode, raw_runtime in raw_runtimes.items():
                if (isinstance(raw_episode, bool)
                        or isinstance(raw_runtime, bool)):
                    raise ValueError
                episode = _exact_int(raw_episode)
                runtime = float(raw_runtime)
                if (episode is None or episode <= 0 or episode in runtimes
                        or not math.isfinite(runtime) or runtime <= 0):
                    raise ValueError
                runtimes[episode] = runtime

        return {"episodes": episodes, "count": count,
                "runtimes_s": runtimes}, []
    except Exception:
        return {}, ["Erwartungsdaten sind ungültig oder unvollständig."]


def _normalise_bridge(bridge):
    """Kanonische Bridge-Daten plus Eingabefehler. Wirft nie."""
    if bridge is None:
        return None, []
    try:
        if not isinstance(bridge, Mapping):
            return {}, ["Bridge-Daten müssen ein Mapping/Objekt sein."]
        out = {"joined": [], "ambiguous": []}
        joined_playlists = set()
        joined_files = set()
        joined_maps = set()
        ambiguous_maps = set()
        for field in ("joined", "ambiguous"):
            raw_items = bridge.get(field)
            if raw_items is None:
                continue
            if isinstance(raw_items, (str, bytes, bytearray, Mapping)):
                raise ValueError
            for raw in list(raw_items):
                if not isinstance(raw, Mapping):
                    raise ValueError
                item = dict(raw)
                if field == "joined":
                    raw_playlist = item.get("playlist")
                    raw_mkv = item.get("mkv")
                    playlist = (raw_playlist.strip()
                                if isinstance(raw_playlist, str) else "")
                    mkv = raw_mkv.strip() if isinstance(raw_mkv, str) else ""
                    segment_map = _normalise_segment_map(
                        item.get("segment_map"))
                    playlist_key = playlist.casefold()
                    mkv_key = mkv.casefold()
                    if (not playlist or not mkv or segment_map is None
                            or playlist_key in joined_playlists
                            or mkv_key in joined_files
                            or segment_map in joined_maps):
                        raise ValueError
                    item["playlist"] = playlist
                    item["mkv"] = mkv
                    item["segment_map"] = segment_map
                    joined_playlists.add(playlist_key)
                    joined_files.add(mkv_key)
                    joined_maps.add(segment_map)
                else:
                    segment_map = _normalise_segment_map(
                        item.get("segment_map"))
                    if segment_map is None:
                        raise ValueError
                    item["segment_map"] = segment_map
                    ambiguous_maps.add(segment_map)
                out[field].append(item)
        if joined_maps & ambiguous_maps:
            raise ValueError
        return out, []
    except Exception:
        return {}, ["Bridge-Daten sind ungültig oder unvollständig."]


def _normalise_tolerance(value):
    """PAL-Toleranz in (0, 0.2] plus Fehlerindikator. Wirft nie."""
    default = _manifest.SETTINGS_DEFAULTS["pal_tolerance"]
    if value is None:
        return default, []
    try:
        if isinstance(value, bool):
            raise ValueError
        tolerance = float(value)
        if not math.isfinite(tolerance) or not 0.0 < tolerance <= 0.2:
            raise ValueError
        return tolerance, []
    except Exception:
        return default, ["PAL-Toleranz muss eine endliche Zahl in (0, 0.2] sein."]


def _fuse_impl(candidates, expected=None, anchors=None, season=None,
               bridge=None, pal_tolerance=None, relative_proof=None):
    """Fusion für EINE Disc. Pure. Wirft nie.

    candidates : analyze-Ergebnis (episodes in Ordnungs-Kette, order, ...)
    expected   : verify_tmdb.merge_expected-Form (episodes/count/runtimes_s)
    anchors    : content_id.collect_anchors()["anchors"]  ({playlist: anchor})
    season     : Staffel aus der Boxset-Config (Anker müssen dazu passen)
    bridge     : bridge.join()-Ergebnis oder None (None = noch keine MKVs)
    relative_proof : reserviert für API-Kompatibilität; untrusted
                     Caller-Attestierungen werden niemals als Ground Truth
                     akzeptiert. Ausschließlich direkte Anker können eine
                     Playlist bestätigen.

    -> {"assignments": [...], "notes": [...], "shift": int|None,
        "anchor_playlists": [...]}  – ein assignment je Episoden-Kandidat mit
    playlist, hypothesis, confidence, sources_agree, status, flag_reason,
    source_file (aus der Brücke, sonst None)."""
    chain, candidate_errors = _normalise_candidates(candidates)
    expected, expected_errors = _normalise_expected(expected)
    bridge, bridge_errors = _normalise_bridge(bridge)
    tol, tolerance_errors = _normalise_tolerance(pal_tolerance)
    try:
        anchors = dict(anchors or {})
    except Exception:
        anchors = {}
    notes = []

    assignments = []
    for p in chain:
        assignments.append({
            "playlist": p.get("playlist"),
            "segment_map": p.get("segment_map"),
            "duration_s": p.get("duration_s"),
            "chapters": p.get("chapters"),
            "source_file": None,
            "hypothesis": None,
            "confidence": None,
            "sources_agree": [],
            "status": None,
            "flag_reason": None,
        })
    try:
        anchor_playlists = sorted(anchors.keys(), key=lambda value: str(value))
    except Exception:
        anchor_playlists = []
    proof = _validated_relative_proof(relative_proof, assignments)
    if relative_proof is not None and proof is None:
        notes.append("Relativordnungs-Beweis ungültig oder unvollständig; "
                     "keine Anker-Propagation.")
    if bridge is not None and not bridge_errors and not candidate_errors:
        candidate_maps = {p["playlist"]: p["segment_map"] for p in chain}
        for joined in bridge.get("joined") or []:
            if (joined.get("playlist") not in candidate_maps
                    or joined.get("segment_map")
                    != candidate_maps.get(joined.get("playlist"))):
                bridge_errors.append(
                    "Bridge-Join passt nicht zur Kandidaten-Segment-Map.")
                break
    input_errors = (candidate_errors + expected_errors + bridge_errors
                    + tolerance_errors)
    out = {"assignments": assignments, "notes": notes,
           "shift": None, "anchor_playlists": anchor_playlists,
           "relative_proof": proof, "input_errors": input_errors}

    # Ungültige öffentliche Eingaben dürfen weder bestätigen noch bis in die
    # eigentliche Fusion gelangen. Das vorhandene Manifest-Vokabular wird
    # konservativ genutzt; ``input_errors`` hält die genaue Ursache fest.
    if candidate_errors or expected_errors:
        _flag_all(assignments, "conflicting_anchors",
                  "Ungültige Kandidaten- oder Erwartungsdaten – keine "
                  "Identifikation durchgeführt.", notes)
        return out
    if tolerance_errors:
        _flag_all(assignments, "runtime_mismatch",
                  "Ungültige PAL-Toleranz – Laufzeitprüfung nicht belastbar.",
                  notes)
        return out
    if bridge_errors:
        _flag_all(assignments, "ambiguous_bridge",
                  "Ungültige Bridge-Daten – kein sicherer MKV-Join.", notes)
        return out
    if not assignments:
        notes.append("Keine Episoden-Kandidaten – nichts zu identifizieren.")
        return out

    n_found = len(assignments)
    exp_eps = list(expected.get("episodes") or [])
    n_expected = (len(exp_eps) if exp_eps else expected.get("count"))

    # ── Vollständigkeits-Klausel (INV-3) – prüft VOR allem anderen ──────────
    if n_expected and n_found < int(n_expected):
        _flag_all(assignments, "count_shortfall",
                  "Fehlbestand: %d gefunden, %d erwartet – mögliche versteckte/"
                  "Arc-Episode, Kapitel-Split prüfen (Brief §7.3/§7.4)."
                  % (n_found, n_expected), notes)
        return out
    if n_expected and n_found > int(n_expected):
        # Mehr Kandidaten als erwartet: Zuordnung wäre ein Ratespiel -> flaggen.
        _flag_all(assignments, "conflicting_anchors",
                  "Mehr Kandidaten (%d) als erwartet (%d) – Struktur und "
                  "Constraint widersprechen sich." % (n_found, n_expected), notes)
        return out

    # ── Stufe 1: Identitäts-Anker (Content-ID) ──────────────────────────────
    idx_of = {a["playlist"]: i for i, a in enumerate(assignments)}
    real_anchors = {}
    identities = {}
    bad_anchor = None
    try:
        expected_season = int(season) if season is not None else None
    except Exception:
        expected_season = None
        bad_anchor = "Erwartete Staffel ist ungültig."
    for pl, raw_anchor in anchors.items():
        if pl not in idx_of:
            notes.append("Anker für %s ignoriert (kein Episoden-Kandidat)." % pl)
            continue
        anc = _normalise_anchor(raw_anchor)
        if anc is None:
            bad_anchor = "Anker %s ist ungültig." % pl
            break
        if expected_season is not None and anc["season"] != expected_season:
            bad_anchor = ("Anker %s meldet Staffel %s, erwartet %s."
                          % (pl, anc["season"], expected_season))
            break
        if exp_eps:
            if anc["episode"] not in exp_eps:
                bad_anchor = ("Anker %s meldet Episode %s außerhalb des "
                              "erwarteten Fensters %s."
                              % (pl, anc["episode"], exp_eps))
                break
        identity = (anc["season"], anc["episode"])
        if identity in identities and identities[identity] != pl:
            bad_anchor = ("Anker %s und %s melden dieselbe Episode S%dE%d."
                          % (identities[identity], pl, identity[0], identity[1]))
            break
        identities[identity] = pl
        real_anchors[pl] = anc
    if bad_anchor:
        _flag_all(assignments, "conflicting_anchors", bad_anchor, notes)
        return out
    if not real_anchors:
        _flag_all(assignments, "no_identity_anchor",
                  "Kein Identitäts-Anker (Content-ID) – Ordnung steht, aber "
                  "nichts wird benannt. Nie raten (INV-0/INV-1).", notes)
        return out

    # Ein Content-ID-Anker beweist nur die Identität genau dieser Playlist.
    # Caller-gelieferte Relativordnungs-Dicts sind untrusted und können diese
    # Grenze nicht erweitern. Unverankerte Titel werden niemals benannt.
    for a in assignments:
        anc = real_anchors.get(a["playlist"])
        if anc:
            a["hypothesis"] = {"season": anc["season"],
                               "episode": anc["episode"]}
            a["confidence"] = anc["confidence"]
            a["sources_agree"] = ["content_id"]
        else:
            a["status"] = _manifest.STATUS_FLAGGED
            a["flag_reason"] = "unproven_relative_order"
    notes.append("Kein intern nachprüfbarer Relativordnungs-Beweis: nur direkte "
                 "Content-ID-Anker bestätigt; keine Propagation.")

    # ── Laufzeit-Constraint (PAL-Toleranz, Brief §7.6) ──────────────────────
    runtimes = expected.get("runtimes_s") or {}
    for a in assignments:
        if not a.get("hypothesis"):
            continue
        ep = a["hypothesis"]["episode"]
        exp_rt = runtimes.get(ep) or runtimes.get(str(ep))
        if not _verify.runtime_compatible(a["duration_s"], exp_rt, tol):
            a["status"] = _manifest.STATUS_FLAGGED
            a["flag_reason"] = "runtime_mismatch"
            notes.append("%s: Laufzeit %.0f s passt nicht zu erwarteten %.0f s "
                         "(±%d %%)." % (a["playlist"], a["duration_s"] or 0,
                                        exp_rt, tol * 100))

    # ── Brücken-Pflicht (INV-2), sobald MKVs existieren ─────────────────────
    if bridge is not None:
        joined = {j.get("playlist"): j for j in (bridge.get("joined") or [])}
        ambiguous = {a_.get("segment_map") for a_ in (bridge.get("ambiguous") or [])}
        for a in assignments:
            j = joined.get(a["playlist"])
            if j:
                a["source_file"] = j.get("mkv")
            elif a["status"] is None:
                a["status"] = _manifest.STATUS_FLAGGED
                a["flag_reason"] = "ambiguous_bridge"
                if a["segment_map"] in ambiguous:
                    notes.append("%s: Segment-Map mehrdeutig – kein sicherer "
                                 "MKV-Join (INV-2)." % a["playlist"])
                else:
                    notes.append("%s: keine MKV über die Segment-Map joinbar "
                                 "(INV-2)." % a["playlist"])

    # ── Statusvergabe: nur der Rest wird confirmed ───────────────────────────
    for a in assignments:
        if a["status"] is None:
            a["status"] = _manifest.STATUS_CONFIRMED
    return out


def fuse(candidates, expected=None, anchors=None, season=None,
         bridge=None, pal_tolerance=None, relative_proof=None):
    """Fail-closed-Wrapper der Identifikationsfusion. Wirft nie."""
    try:
        return _fuse_impl(
            candidates, expected=expected, anchors=anchors, season=season,
            bridge=bridge, pal_tolerance=pal_tolerance,
            relative_proof=relative_proof)
    except Exception:
        note = "Interner Identify-Eingabefehler – keine Identifikation durchgeführt."
        return {
            "assignments": [], "notes": [note], "shift": None,
            "anchor_playlists": [], "relative_proof": None,
            "input_errors": [note],
        }


def apply_to_manifest(manifest_dict, fusion):
    """Schreibt die Fusion in ein Disc-Manifest (Brief §6.2, Lebenszyklus:
    identify schreibt das Manifest fort). Pure (verändert die Kopie)."""
    m = json.loads(json.dumps(manifest_dict or {}))
    by_pl = {a["playlist"]: a for a in (fusion or {}).get("assignments", [])}
    for e in m.get("episodes", []):
        a = by_pl.get(e.get("playlist"))
        if not a:
            continue
        e["source_file"] = a["source_file"]
        e["hypothesis"] = a["hypothesis"]
        e["confidence"] = a["confidence"]
        e["sources_agree"] = a["sources_agree"]
        e["status"] = a["status"]
        e["flag_reason"] = a["flag_reason"]
        e["reject_reason"] = None
    return m


def build_review_manifest(fusion):
    """`review_manifest.json` = die geflaggten Einträge (Contract §2). INV-8:
    diese Einträge werden NIE automatisch bewegt – sie warten auf den Menschen."""
    items = []
    for a in (fusion or {}).get("assignments", []):
        if a.get("status") == _manifest.STATUS_FLAGGED:
            items.append({"playlist": a["playlist"],
                          "flag_reason": a["flag_reason"],
                          "hypothesis": a["hypothesis"],
                          "duration_s": a["duration_s"],
                          "segment_map": a["segment_map"]})
    return {"flagged": items, "notes": list((fusion or {}).get("notes") or [])}


def build_cache_entry(candidates, fusion, content_id_method,
                      content_id_value, ordering_source="disc"):
    """Cache-Eintrag (Contract §3.3) – nur sinnvoll, wenn ALLE Episoden
    confirmed sind. Das Schreiben selbst MUSS durch
    manifest.cache_write_allowed() (INV-5) laufen. Pure; None wenn nicht alle
    confirmed."""
    ass = (fusion or {}).get("assignments") or []
    if not ass or any(a.get("status") != _manifest.STATUS_CONFIRMED for a in ass):
        return None
    import hashlib
    maps = sorted(a["segment_map"] for a in ass)
    all_pl = list((candidates or {}).get("episodes") or []) \
        + list((candidates or {}).get("play_all") or [])
    mapping = {}
    for a in ass:
        mapping[a["playlist"]] = {"episode": a["hypothesis"]["episode"],
                                  "type": "episode"}
    for p in (candidates or {}).get("play_all") or []:
        mapping[p["playlist"]] = {"type": "play_all"}
    n_total = len(all_pl) + len((candidates or {}).get("rejected") or [])
    return {
        "cache_key": {
            "playlist_segment_map_hash":
                hashlib.sha256("|".join(maps).encode("utf-8")).hexdigest(),
            "playlist_count": max(n_total, 1),
            "episode_playlist_count": len(ass),
            "content_id_method": content_id_method,
            "content_id_value": content_id_value,
            "ordering_source": ordering_source,
        },
        "mapping": mapping,
        "verification_method": "content_id_%s" % content_id_method,
    }


def _run_identify_impl(candidates, manifest_dict, expected=None, anchors=None,
                       season=None, bridge=None, out_dir=None,
                       pal_tolerance=None, relative_proof=None):
    """Komplette identify-Stufe inkl. Artefakte (Contract §2):
    identification.json, review_manifest.json, fortgeschriebenes
    disc_manifest.json. Wirft nie.
    -> {ok, fusion, manifest, review, errors, written}"""
    res = {"ok": False, "fusion": None, "manifest": None, "review": None,
           "errors": [], "written": []}
    fusion = fuse(candidates, expected=expected, anchors=anchors,
                  season=season, bridge=bridge, pal_tolerance=pal_tolerance,
                  relative_proof=relative_proof)
    res["fusion"] = fusion
    res["errors"] += list(fusion.get("input_errors") or [])
    m = apply_to_manifest(manifest_dict, fusion)
    res["manifest"] = m
    res["review"] = build_review_manifest(fusion)
    res["errors"] += _manifest.validate_disc_manifest(m)
    if out_dir and not res["errors"]:
        out = Path(out_dir)
        try:
            _manifest.atomic_write_text(
                out / "identification.json",
                json.dumps({"expected": {k: v for k, v in (expected or {}).items()
                                         if k != "runtimes_s"},
                            "runtimes_known": sorted(
                                (expected or {}).get("runtimes_s", {}) or {}),
                            "anchors": anchors or {},
                            "shift": fusion["shift"],
                            "relative_proof": fusion.get("relative_proof"),
                            "assignments": fusion["assignments"],
                            "notes": fusion["notes"]},
                           ensure_ascii=False, indent=2, default=str))
            res["written"].append(str(out / "identification.json"))
            _manifest.atomic_write_text(
                out / "review_manifest.json",
                json.dumps(res["review"], ensure_ascii=False, indent=2))
            res["written"].append(str(out / "review_manifest.json"))
        except Exception as e:
            res["errors"].append("identify-Artefakte: %s" % e)
        errs = _manifest.save_disc_manifest(m, out / "disc_manifest.json")
        res["errors"] += errs
        if not errs:
            res["written"].append(str(out / "disc_manifest.json"))
    res["ok"] = not res["errors"]
    return res


def run_identify(candidates, manifest_dict, expected=None, anchors=None,
                 season=None, bridge=None, out_dir=None, pal_tolerance=None,
                 relative_proof=None):
    """Fail-closed-Wrapper der kompletten Identify-Stufe. Wirft nie."""
    try:
        return _run_identify_impl(
            candidates, manifest_dict, expected=expected, anchors=anchors,
            season=season, bridge=bridge, out_dir=out_dir,
            pal_tolerance=pal_tolerance, relative_proof=relative_proof)
    except Exception:
        note = "Interner Identify-Fehler – keine Ergebnisse übernommen."
        return {
            "ok": False,
            "fusion": {
                "assignments": [], "notes": [note], "shift": None,
                "anchor_playlists": [], "relative_proof": None,
                "input_errors": [note],
            },
            "manifest": None,
            "review": {"flagged": [], "notes": [note]},
            "errors": [note],
            "written": [],
        }
