# core/manifest.py  –  Datenverträge der Pipeline (Contract §3 / Brief §6)
#
# Phase 0 (M0): NUR Schemata – Laden, Validieren, Speichern, Migration.
# Kein Pipeline-Code (Contract Phase 0: "Do NOT build: any pipeline logic").
#
# Drei Schemata, ein Modul:
#   1. Boxset-Konfiguration   config/boxsets/<serie>.yaml          (Brief §6.1 / Contract §3.1)
#   2. Disc-Manifest          output/<disc_id>/disc_manifest.json  (Brief §6.2 / Contract §3.2)
#   3. Cache-Eintrag          Brief Appendix A = Contract §3.3     (identisches Schema)
# Dazu: globale Einstellungen (Brief §6.3) und die INV-5-Migration von disc_orders.json.
#
# Konventionen wie im restlichen core/: reine, testbare Funktionen; Validierung
# gibt immer eine Fehlerliste zurück (leer = gültig) und wirft nie.
import json
import os
import functools
import tempfile
from pathlib import Path

try:
    import yaml  # PyYAML – nur für boxset.yaml/settings.yaml (requirements.txt)
except Exception:            # pragma: no cover - Umgebung ohne PyYAML
    yaml = None


# ── Statusmodell (Contract §1) ────────────────────────────────────────────────

STATUS_CONFIRMED = "confirmed"
STATUS_FLAGGED   = "flagged"
STATUS_REJECTED  = "rejected"
STATUSES = (STATUS_CONFIRMED, STATUS_FLAGGED, STATUS_REJECTED)

FLAG_REASONS = (
    "no_identity_anchor",         # kein Content-ID-Treffer
    "conflicting_anchors",        # zwei Content-ID-Treffer widersprechen sich
    "count_shortfall",            # gefunden < erwartet (INV-3, versteckte/Arc-Episode)
    "runtime_mismatch",           # außerhalb der PAL-Toleranz
    "ambiguous_bridge",           # MKV nicht eindeutig einer Playlist zuzuordnen
    "unproven_relative_order",    # Identität bekannt, relative Kette nicht bewiesen
    "cross_disc_seam_uncertain",  # Naht zur Nachbar-Disc nicht auflösbar
    "arc_master_split_needed",    # mehrere Episoden in einer Playlist -> Kapitel-Split
)

REJECT_REASONS = (
    "duplicate_candidate",             # gleiche Segment-Map wie behaltener Kandidat
    "non_episode_extra",               # Menüs, Bumper, Loops
    "fake_playlist",                   # Obfuskations-Artefakt
    "runtime_outside_episode_window",  # Dauer-Prior
    "structural_playlist",             # Play-All u. ä. – bleibt als Ordnungsquelle in Artefakten
)

ORDERING_SOURCES = ("disc", "airdate", "dvd", "absolute")

# INV-5: Nur so verifizierte Mappings dürfen in den Ergebnis-Cache.
CONTENT_ID_PREFIX = "content_id_"


# ── Hilfen ────────────────────────────────────────────────────────────────────

def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_str(v):
    return isinstance(v, str) and v.strip() != ""


def _atomic_write_text(path, text):
    """Schreibt *text* ueber eine eindeutige Temp-Datei. Wirft nie.

    Der Rueckgabewert ist absichtlich immer ``None``. Aufrufer, die Erfolg
    melden muessen, verifizieren die Zieldatei deshalb explizit mit
    :func:`_write_verified`.
    """
    fd = None
    tmp_name = None
    try:
        if not isinstance(text, str):
            return None
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            fd = None
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
        tmp_name = None
    except Exception:
        pass
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass
        if tmp_name is not None:
            try:
                Path(tmp_name).unlink(missing_ok=True)
            except Exception:
                pass
    return None


def _stat_signature(path):
    """Kleine Identitaets-Signatur, damit ein No-op nicht als Write gilt."""
    try:
        stat = Path(path).stat()
        return (stat.st_dev, stat.st_ino, stat.st_size,
                stat.st_mtime_ns, stat.st_ctime_ns)
    except Exception:
        return None


def _write_verified(path, text):
    """Atomar schreiben und den tatsaechlichen Austausch verifizieren."""
    try:
        target = Path(path)
        before = _stat_signature(target)
        _atomic_write_text(target, text)
        after = _stat_signature(target)
        if after is None or (before is not None and after == before):
            return False
        return target.read_text(encoding="utf-8") == text
    except Exception:
        return False


# öffentlich, damit andere Module (z. B. analyze) Artefakte gleich schreiben
atomic_write_text = _atomic_write_text


# ── 1. Boxset-Konfiguration (Brief §6.1 / Contract §3.1) ─────────────────────

def validate_boxset(data):
    """Fehlerliste (leer = gültig). Pflicht: series, box_id, ordering_source, discs."""
    errs = []
    if not isinstance(data, dict):
        return ["boxset: kein Mapping/Objekt"]
    if not _is_str(data.get("series")):
        errs.append("boxset: 'series' fehlt oder leer")
    if not _is_str(data.get("box_id")):
        errs.append("boxset: 'box_id' fehlt oder leer (Cross-Disc, Contract §3.1)")
    if data.get("ordering_source") not in ORDERING_SOURCES:
        errs.append("boxset: 'ordering_source' muss eines von %s sein" % (ORDERING_SOURCES,))
    for k in ("tmdb_id", "tvdb_id"):
        if k in data and data[k] is not None and not _is_int(data[k]):
            errs.append("boxset: '%s' muss eine Zahl sein" % k)
    if "total_discs" in data and data["total_discs"] is not None and not (
            _is_int(data["total_discs"]) and data["total_discs"] >= 1):
        errs.append("boxset: 'total_discs' muss >= 1 sein")

    discs = data.get("discs")
    if not isinstance(discs, list) or not discs:
        errs.append("boxset: 'discs' fehlt oder ist leer")
        return errs
    seen_idx = set()
    for i, d in enumerate(discs):
        p = "boxset discs[%d]" % i
        if not isinstance(d, dict):
            errs.append(p + ": kein Mapping/Objekt")
            continue
        if not _is_str(d.get("id")):
            errs.append(p + ": 'id' fehlt")
        if not (_is_int(d.get("disc_index")) and d["disc_index"] >= 1):
            errs.append(p + ": 'disc_index' muss >= 1 sein")
        elif d["disc_index"] in seen_idx:
            errs.append(p + ": 'disc_index' %d doppelt" % d["disc_index"])
        else:
            seen_idx.add(d["disc_index"])
        if not (_is_int(d.get("season")) and d["season"] >= 0):
            errs.append(p + ": 'season' muss >= 0 sein")
        eps = d.get("episodes")
        off = d.get("episode_offset")
        if eps is None and off is None:
            errs.append(p + ": 'episode_offset' oder 'episodes' nötig")
        if off is not None and not (_is_int(off) and off >= 1):
            errs.append(p + ": 'episode_offset' muss >= 1 sein")
        if eps is not None:
            # explizite Liste (nicht zusammenhängende Folgen, z. B. Airdate-Zählung);
            # überstimmt episode_offset (Brief §6.1)
            if not (isinstance(eps, list) and eps
                    and all(_is_int(e) and e >= 1 for e in eps)):
                errs.append(p + ": 'episodes' muss eine Liste positiver Zahlen sein")
            elif len(set(eps)) != len(eps):
                errs.append(p + ": 'episodes' enthält Duplikate")
    return errs


def load_boxset(path):
    """-> (dict, fehlerliste). Liest YAML und validiert."""
    if yaml is None:
        return {}, ["PyYAML fehlt – 'pip install pyyaml' (requirements.txt)"]
    try:
        raw = Path(path).read_text(encoding="utf-8")
        data = yaml.safe_load(raw)
    except Exception as e:
        return {}, ["boxset: %s nicht lesbar: %s" % (path, e)]
    data = data if isinstance(data, dict) else {}
    return data, validate_boxset(data)


def save_boxset(data, path):
    """Validiert und schreibt YAML. -> Fehlerliste; bei Fehlern wird NICHT geschrieben."""
    errs = validate_boxset(data)
    if errs:
        return errs
    if yaml is None:
        return ["PyYAML fehlt – 'pip install pyyaml' (requirements.txt)"]
    try:
        text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    except Exception as e:
        return ["boxset: nicht serialisierbar: %s" % e]
    if not _write_verified(path, text):
        return ["boxset: Datei konnte nicht atomar geschrieben werden"]
    return []


# ── 2. Disc-Manifest (Brief §6.2 / Contract §3.2) ────────────────────────────

# Alle Felder müssen ab Tag eins EXISTIEREN (Contract §3) – Identifikations-
# Felder bleiben null, bis identify das Manifest fortschreibt (Brief §6.2).
_EPISODE_KEYS = (
    "source_file", "playlist", "segment_map", "duration_s", "chapters",
    "size_bytes", "hypothesis", "confidence", "sources_agree", "status",
    "flag_reason", "reject_reason",
)


def new_episode_entry(playlist, segment_map,
                      duration_s=0, chapters=0, size_bytes=0, source_file=None):
    """Struktur-Eintrag, wie ihn `analyze` anlegt – Identifikation noch null.
    `source_file` (die MKV) kommt erst mit rip/bridge und bleibt bis dahin null."""
    return {
        "source_file": source_file,
        "playlist": playlist,
        "segment_map": segment_map,       # Join- + Cache-Schlüssel (INV-7)
        "duration_s": duration_s,
        "chapters": chapters,
        "size_bytes": size_bytes,
        "hypothesis": None,
        "confidence": None,
        "sources_agree": [],
        "status": None,
        "flag_reason": None,
        "reject_reason": None,
    }


def new_disc_manifest(box_id, disc_id, disc_index, total_discs=None,
                      menu_type=None, span_hypothesis=None):
    """Manifest-Skelett mit allen Tag-eins-Feldern (Cross-Disc inklusive)."""
    return {
        "box_id": box_id,
        "disc_index": disc_index,
        "total_discs": total_discs,
        "disc_id": disc_id,
        "menu_type": menu_type,
        "local_episode_span": {"hypothesis": span_hypothesis, "resolved": False},
        "unresolved_before": False,
        "unresolved_after": False,
        "episodes": [],
    }


def _validate_segment_map(sm):
    if not _is_str(sm):
        return False
    parts = [p.strip() for p in sm.split(",")]
    return bool(parts) and all(p.isdigit() for p in parts)


def _validate_episode(e, p, errs):
    for k in _EPISODE_KEYS:
        if k not in e:
            errs.append(p + ": Feld '%s' fehlt (Tag-eins-Schema, Contract §3)" % k)
    sf = e.get("source_file")
    if sf is not None and not _is_str(sf):
        errs.append(p + ": 'source_file' muss null (vor bridge) oder Dateiname sein")
    pl = e.get("playlist")
    if not (_is_str(pl) and pl.lower().endswith(".mpls")):
        errs.append(p + ": 'playlist' muss auf .mpls enden")
    if not _validate_segment_map(e.get("segment_map")):
        errs.append(p + ": 'segment_map' muss kommagetrennte Clip-Nummern enthalten (INV-7)")
    if not (_is_num(e.get("duration_s")) and e["duration_s"] >= 0):
        errs.append(p + ": 'duration_s' muss >= 0 sein")
    for k in ("chapters", "size_bytes"):
        if not (_is_int(e.get(k)) and e[k] >= 0):
            errs.append(p + ": '%s' muss >= 0 sein" % k)

    hyp = e.get("hypothesis")
    if hyp is not None and not (isinstance(hyp, dict)
                                and _is_int(hyp.get("season")) and hyp["season"] >= 0
                                and _is_int(hyp.get("episode")) and hyp["episode"] >= 1):
        errs.append(p + ": 'hypothesis' muss null oder {season, episode} sein")
    conf = e.get("confidence")
    if conf is not None and not (_is_num(conf) and 0.0 <= conf <= 1.0):
        errs.append(p + ": 'confidence' muss null oder 0..1 sein")
    if not isinstance(e.get("sources_agree"), list):
        errs.append(p + ": 'sources_agree' muss eine Liste sein")

    st = e.get("status")
    fr, rr = e.get("flag_reason"), e.get("reject_reason")
    if st is not None and st not in STATUSES:
        errs.append(p + ": unbekannter status '%s'" % st)
    if st == STATUS_FLAGGED and fr not in FLAG_REASONS:
        errs.append(p + ": status=flagged verlangt flag_reason aus Contract §1")
    if st == STATUS_REJECTED and rr not in REJECT_REASONS:
        errs.append(p + ": status=rejected verlangt reject_reason aus Contract §1")
    if st != STATUS_FLAGGED and fr is not None:
        errs.append(p + ": flag_reason gesetzt, aber status != flagged")
    if st != STATUS_REJECTED and rr is not None:
        errs.append(p + ": reject_reason gesetzt, aber status != rejected")
    if st == STATUS_CONFIRMED and (hyp is None or conf is None):
        errs.append(p + ": status=confirmed verlangt hypothesis + confidence")


def validate_disc_manifest(data):
    """Fehlerliste (leer = gültig) für das Disc-Manifest (Brief §6.2)."""
    errs = []
    if not isinstance(data, dict):
        return ["manifest: kein Mapping/Objekt"]
    if not _is_str(data.get("box_id")):
        errs.append("manifest: 'box_id' fehlt (Cross-Disc, Tag-eins-Feld)")
    if not (_is_int(data.get("disc_index")) and data["disc_index"] >= 1):
        errs.append("manifest: 'disc_index' muss >= 1 sein")
    td = data.get("total_discs", "FEHLT")
    if td == "FEHLT":
        errs.append("manifest: 'total_discs' fehlt (null erlaubt, Feld nicht)")
    elif td is not None and not (_is_int(td) and td >= 1):
        errs.append("manifest: 'total_discs' muss null oder >= 1 sein")
    if not _is_str(data.get("disc_id")):
        errs.append("manifest: 'disc_id' fehlt")
    if "menu_type" not in data:
        errs.append("manifest: 'menu_type' fehlt (null erlaubt, Feld nicht)")

    span = data.get("local_episode_span")
    if not isinstance(span, dict) or "hypothesis" not in span or "resolved" not in span:
        errs.append("manifest: 'local_episode_span' braucht {hypothesis, resolved}")
    else:
        h = span["hypothesis"]
        if h is not None and not (isinstance(h, list) and len(h) == 2
                                  and all(_is_int(x) and x >= 1 for x in h)):
            errs.append("manifest: local_episode_span.hypothesis muss null oder [von, bis] sein")
        if not isinstance(span["resolved"], bool):
            errs.append("manifest: local_episode_span.resolved muss bool sein")
    for k in ("unresolved_before", "unresolved_after"):
        if not isinstance(data.get(k), bool):
            errs.append("manifest: '%s' muss bool sein (Cross-Disc-Naht)" % k)

    eps = data.get("episodes")
    if not isinstance(eps, list):
        errs.append("manifest: 'episodes' muss eine Liste sein")
        return errs
    for i, e in enumerate(eps):
        p = "manifest episodes[%d]" % i
        if not isinstance(e, dict):
            errs.append(p + ": kein Mapping/Objekt")
            continue
        _validate_episode(e, p, errs)
    return errs


def load_disc_manifest(path):
    """-> (dict, fehlerliste)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as e:
        return {}, ["manifest: %s nicht lesbar: %s" % (path, e)]
    data = data if isinstance(data, dict) else {}
    return data, validate_disc_manifest(data)


def save_disc_manifest(data, path):
    """Validiert und schreibt JSON. -> Fehlerliste; bei Fehlern wird NICHT geschrieben."""
    errs = validate_disc_manifest(data)
    if errs:
        return errs
    try:
        text = json.dumps(data, ensure_ascii=False, indent=2)
    except Exception as e:
        return ["manifest: nicht serialisierbar: %s" % e]
    if not _write_verified(path, text):
        return ["manifest: Datei konnte nicht atomar geschrieben werden"]
    return []


# ── 3. Cache-Eintrag (Brief Appendix A = Contract §3.3) ──────────────────────

def validate_cache_entry(entry):
    """Fehlerliste für einen Ergebnis-Cache-Eintrag (identisches Schema in Brief/Contract)."""
    errs = []
    if not isinstance(entry, dict):
        return ["cache: kein Mapping/Objekt"]
    key = entry.get("cache_key")
    if not isinstance(key, dict):
        errs.append("cache: 'cache_key' fehlt")
    else:
        if not _is_str(key.get("playlist_segment_map_hash")):
            errs.append("cache: cache_key.playlist_segment_map_hash fehlt (INV-7)")
        if not (_is_int(key.get("playlist_count")) and key["playlist_count"] >= 1):
            errs.append("cache: cache_key.playlist_count muss >= 1 sein")
        epc = key.get("episode_playlist_count")
        if not (_is_int(epc) and epc >= 0):
            errs.append("cache: cache_key.episode_playlist_count muss >= 0 sein")
        for k in ("content_id_method", "content_id_value"):
            if not _is_str(key.get(k)):
                errs.append("cache: cache_key.%s fehlt" % k)
        if key.get("ordering_source") not in ORDERING_SOURCES:
            errs.append("cache: cache_key.ordering_source muss eines von %s sein"
                        % (ORDERING_SOURCES,))
    mapping = entry.get("mapping")
    if not isinstance(mapping, dict) or not mapping:
        errs.append("cache: 'mapping' fehlt oder ist leer")
    else:
        for mpls, m in mapping.items():
            p = "cache mapping['%s']" % mpls
            if not str(mpls).lower().endswith(".mpls"):
                errs.append(p + ": Schlüssel muss auf .mpls enden")
            if not isinstance(m, dict) or m.get("type") not in ("episode", "play_all"):
                errs.append(p + ": 'type' muss episode|play_all sein")
                continue
            if m["type"] == "episode" and not (_is_int(m.get("episode"))
                                               and m["episode"] >= 1):
                errs.append(p + ": type=episode verlangt 'episode' >= 1")
    if not _is_str(entry.get("verification_method")):
        errs.append("cache: 'verification_method' fehlt")
    return errs


def cache_write_allowed(entry):
    """INV-5-Torwächter: -> (bool, begründung).

    Ein Eintrag darf NUR in den Cache, wenn er schemagültig ist UND die
    Verifikation eine Content-ID-Methode war. Struktur-/Menü-/`flagged`-
    Ergebnisse werden hier abgewiesen – ohne Ausnahme.
    """
    errs = validate_cache_entry(entry)
    if errs:
        return False, errs[0]
    vm = entry["verification_method"]
    if not vm.startswith(CONTENT_ID_PREFIX):
        return False, ("INV-5: verification_method '%s' ist nicht Content-ID-"
                       "verifiziert – Cache-Schreiben verweigert" % vm)
    return True, "ok"


# ── Globale Einstellungen (Brief §6.3) ───────────────────────────────────────

SETTINGS_DEFAULTS = {
    "content_id_threshold": 0.85,  # Contract §5 – konservativ starten
    "pal_tolerance": 0.08,         # relative Laufzeit-Toleranz (±6–8 %, Brief §7.6)
    "paths": {
        "makemkvcon": "C:/Program Files (x86)/MakeMKV/makemkvcon64.exe",
        "filebot": "filebot",
    },
    "api_keys_env": {
        "tmdb": "TMDB_API_KEY",
        "opensubtitles": "OPENSUBTITLES_API_KEY",
    },
}


def load_settings(path):
    """-> (settings, fehlerliste). Fehlende Datei/Schlüssel => Defaults, kein Fehler.
    Ungültige Werte werden gemeldet und durch den Default ersetzt."""
    out = json.loads(json.dumps(SETTINGS_DEFAULTS))  # tiefe Kopie
    errs = []
    p = Path(path)
    if not p.exists():
        return out, errs
    if yaml is None:
        return out, ["PyYAML fehlt – 'pip install pyyaml' (requirements.txt)"]
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except Exception as e:
        return out, ["settings: %s nicht lesbar: %s" % (path, e)]
    if not isinstance(data, dict):
        return out, ["settings: kein Mapping/Objekt – Defaults verwendet"]

    v = data.get("content_id_threshold", out["content_id_threshold"])
    if _is_num(v) and 0.0 < v <= 1.0:
        out["content_id_threshold"] = float(v)
    else:
        errs.append("settings: content_id_threshold muss in (0, 1] liegen – Default %.2f"
                    % SETTINGS_DEFAULTS["content_id_threshold"])
    v = data.get("pal_tolerance", out["pal_tolerance"])
    if _is_num(v) and 0.0 < v <= 0.2:
        out["pal_tolerance"] = float(v)
    else:
        errs.append("settings: pal_tolerance muss in (0, 0.2] liegen – Default %.2f"
                    % SETTINGS_DEFAULTS["pal_tolerance"])
    for grp in ("paths", "api_keys_env"):
        if isinstance(data.get(grp), dict):
            for k, val in data[grp].items():
                if _is_str(val):
                    out[grp][str(k)] = val
    return out, errs


# ── INV-5-Migration: disc_orders.json -> Hypothesen ──────────────────────────

def disc_orders_to_hypotheses(orders):
    """Legacy-`disc_orders.json` (Signatur -> mpls-Liste) als HYPOTHESEN kennzeichnen.

    Die gemerkten Reihenfolgen stammen aus dem Struktur-Konsens (Voting) und
    sind nie Content-ID-verifiziert. Sie dürfen darum NIE als verifizierter
    Cache gelesen werden (INV-5) – nur als Ausgangs-Hypothese für `identify`.
    """
    out = {}
    if not isinstance(orders, dict):
        return out
    for sig, order in orders.items():
        if not isinstance(order, (list, tuple)):
            continue
        out[str(sig)] = {
            "mpls_order": list(order),
            "verified": False,                 # nie Content-ID-verifiziert
            "may_write_cache": False,          # INV-5: hart gesperrt
            "source": "disc_orders_legacy",
        }
    return out


# Oeffentliche Contract-Funktionen duerfen auch bei exotischen/mutierten
# Objekten nicht werfen. Die eigentliche Validierungslogik bleibt oben gut
# lesbar; diese letzte Schutzschicht faengt Fehler aus Fremdobjekten ab.
def _never_throws(default_factory):
    def decorate(func):
        @functools.wraps(func)
        def guarded(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception:
                try:
                    return default_factory()
                except Exception:
                    return None
        return guarded
    return decorate


def _default_settings_result():
    return ({
        "content_id_threshold": SETTINGS_DEFAULTS["content_id_threshold"],
        "pal_tolerance": SETTINGS_DEFAULTS["pal_tolerance"],
        "paths": dict(SETTINGS_DEFAULTS["paths"]),
        "api_keys_env": dict(SETTINGS_DEFAULTS["api_keys_env"]),
    }, ["settings: ungueltige Eingabe - Defaults verwendet"])


validate_boxset = _never_throws(
    lambda: ["boxset: ungueltige Eingabe"])(validate_boxset)
load_boxset = _never_throws(
    lambda: ({}, ["boxset: ungueltige Eingabe"]))(load_boxset)
save_boxset = _never_throws(
    lambda: ["boxset: ungueltige Eingabe"])(save_boxset)
new_episode_entry = _never_throws(dict)(new_episode_entry)
new_disc_manifest = _never_throws(dict)(new_disc_manifest)
validate_disc_manifest = _never_throws(
    lambda: ["manifest: ungueltige Eingabe"])(validate_disc_manifest)
load_disc_manifest = _never_throws(
    lambda: ({}, ["manifest: ungueltige Eingabe"]))(load_disc_manifest)
save_disc_manifest = _never_throws(
    lambda: ["manifest: ungueltige Eingabe"])(save_disc_manifest)
validate_cache_entry = _never_throws(
    lambda: ["cache: ungueltige Eingabe"])(validate_cache_entry)
cache_write_allowed = _never_throws(
    lambda: (False, "cache: ungueltige Eingabe"))(cache_write_allowed)
load_settings = _never_throws(_default_settings_result)(load_settings)
disc_orders_to_hypotheses = _never_throws(dict)(disc_orders_to_hypotheses)
