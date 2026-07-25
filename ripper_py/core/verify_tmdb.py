# core/verify_tmdb.py  –  Erwartungs-Constraints (M2, Phase 1b)
#
# Contract §6 (Scope-Klammer): Dieses Modul identifiziert NIE Disc-Inhalte.
# Es liefert nur CONSTRAINTS: erwartete Episodenzahl/-nummern, erwartete
# Laufzeiten (relative PAL-Toleranz ±6–8 %, Brief §7.6), Originalsprache.
# Es ist Plausibilitäts-, keine Wahrheitsquelle (Stufe 0 der Fusionsregel).
import json
from pathlib import Path

try:                                  # als Paket importiert
    from . import manifest as _manifest
except ImportError:                   # standalone ('core' auf sys.path)
    import manifest as _manifest

PAL_TOLERANCE = _manifest.SETTINGS_DEFAULTS["pal_tolerance"]   # 0.08


def runtime_compatible(actual_s, expected_s, tolerance=PAL_TOLERANCE):
    """Relative Toleranz, nicht absolute Sekunden (25-fps-PAL läuft ~4 % kürzer).
    Ohne Erwartungswert (None/0) gibt es keinen Constraint -> True. Pure."""
    try:
        if not expected_s:
            return True
        actual_s = float(actual_s or 0)
        expected_s = float(expected_s)
        return abs(actual_s - expected_s) <= tolerance * expected_s
    except Exception:
        return False


def expected_for_disc(boxset, disc_index, season_total=None):
    """Erwartete Episodennummern einer Disc aus der Boxset-YAML (Brief §6.1).

    Explizite `episodes`-Liste gewinnt; sonst episode_offset bis zum Offset der
    Folge-Disc (bzw. bis season_total für die letzte Disc). Kann die Anzahl
    nicht bestimmt werden, sagt das Ergebnis das ehrlich (count=None) –
    die Vollständigkeits-Klausel braucht die Anzahl (INV-3). Pure."""
    out = {"episodes": None, "count": None, "season": None, "errors": []}
    discs = sorted((boxset or {}).get("discs") or [],
                   key=lambda d: d.get("disc_index") or 0)
    me = next((d for d in discs if d.get("disc_index") == disc_index), None)
    if me is None:
        out["errors"].append("Disc %s nicht in der Boxset-Config" % disc_index)
        return out
    out["season"] = me.get("season")
    if me.get("episodes"):
        out["episodes"] = list(me["episodes"])
        out["count"] = len(out["episodes"])
        return out
    off = me.get("episode_offset")
    if off is None:
        out["errors"].append("Disc %s: weder episodes noch episode_offset" % disc_index)
        return out
    nxt = next((d for d in discs
                if (d.get("disc_index") or 0) > disc_index
                and d.get("season") == me.get("season")
                and d.get("episode_offset")), None)
    if nxt is not None:
        end = int(nxt["episode_offset"]) - 1
    elif season_total:
        end = int(season_total)
    else:
        out["errors"].append(
            "Disc %s: letzte Disc der Staffel und keine Gesamtzahl bekannt "
            "(TMDB season_total nötig)" % disc_index)
        return out
    if end < int(off):
        out["errors"].append("Disc %s: Episodenfenster leer (%s..%s)"
                             % (disc_index, off, end))
        return out
    out["episodes"] = list(range(int(off), end + 1))
    out["count"] = len(out["episodes"])
    return out


def fetch_expected(tmdb_id, season, api_key, http_get=None, timeout_s=20):
    """Erwartungswerte von TMDB: Episodenzahl + Laufzeiten (Sekunden) +
    Originalsprache. `http_get(url, params) -> dict` ist injizierbar (Tests);
    Default nutzt `requests`. Wirft nie.
    -> {count, runtimes_s: {ep: sec}, original_language, errors}"""
    out = {"count": None, "runtimes_s": {}, "original_language": None, "errors": []}
    if not api_key:
        out["errors"].append("kein TMDB-API-Key")
        return out

    def _default_get(url, params):
        import requests
        r = requests.get(url, params=params, timeout=timeout_s)
        r.raise_for_status()
        return r.json()

    get = http_get or _default_get
    base = "https://api.themoviedb.org/3"
    try:
        show = get("%s/tv/%s" % (base, tmdb_id), {"api_key": api_key})
        out["original_language"] = (show or {}).get("original_language")
    except Exception as e:
        out["errors"].append("TMDB tv/%s: %s" % (tmdb_id, e))
    try:
        sea = get("%s/tv/%s/season/%s" % (base, tmdb_id, season),
                  {"api_key": api_key})
        eps = (sea or {}).get("episodes") or []
        out["count"] = len(eps) or None
        for e in eps:
            n, rt = e.get("episode_number"), e.get("runtime")
            if n and rt:
                out["runtimes_s"][int(n)] = int(rt) * 60
    except Exception as e:
        out["errors"].append("TMDB season %s: %s" % (season, e))
    return out


def merge_expected(from_boxset, from_tmdb=None):
    """Kombiniert Boxset-Fenster (Nummern) mit TMDB (Laufzeiten/Sprache).
    Das Boxset bestimmt die Nummern; TMDB liefert Laufzeiten je Nummer. Pure."""
    out = {"episodes": (from_boxset or {}).get("episodes"),
           "count": (from_boxset or {}).get("count"),
           "season": (from_boxset or {}).get("season"),
           "runtimes_s": {}, "original_language": None,
           "errors": list((from_boxset or {}).get("errors") or [])}
    if from_tmdb:
        out["original_language"] = from_tmdb.get("original_language")
        out["errors"] += list(from_tmdb.get("errors") or [])
        rts = from_tmdb.get("runtimes_s") or {}
        for ep in (out["episodes"] or rts.keys()):
            if ep in rts:
                out["runtimes_s"][ep] = rts[ep]
    return out


def save_expected(expected, out_dir):
    """Artefakt `tmdb_expected.json` (Contract §2). -> Pfad oder None."""
    try:
        p = Path(out_dir) / "tmdb_expected.json"
        data = dict(expected or {})
        # JSON-Schlüssel müssen Strings sein
        data["runtimes_s"] = {str(k): v
                              for k, v in (data.get("runtimes_s") or {}).items()}
        _manifest.atomic_write_text(p, json.dumps(data, ensure_ascii=False, indent=2))
        return str(p)
    except Exception:
        return None
