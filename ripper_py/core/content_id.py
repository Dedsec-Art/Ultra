# core/content_id.py  –  Identitäts-Anker: MVP-Adapter (Teil von M6, Phase 1b)
#
# Contract §5: Der Adapter liefert Identitäts-ANKER (Playlist/MKV -> S/E) mit
# Konfidenz. Entscheidung hier: Schwelle (CONTENT_ID_THRESHOLD, config §6.3),
# Konflikt-Erkennung, und die oberste Regel: **ein Anker wird NIE geraten** –
# kein Treffer über der Schwelle => kein Anker (identify flaggt dann).
#
# Die Text-Gewinnung (PGS-OCR/Whisper) und der OpenSubtitles-Abgleich stecken
# hinter der `matcher`-Schnittstelle: matcher(key) -> [{season, episode,
# confidence, method}, ...]. Vorhandene Wege in ripper_py (mkv-match/Whisper,
# tvidentify OCR+Gemini) lassen sich als solche Matcher anschließen; für
# Tests/Handbetrieb gibt es den JSON-Matcher.
import json
from pathlib import Path

try:                                  # als Paket importiert
    from . import manifest as _manifest
except ImportError:                   # standalone ('core' auf sys.path)
    import manifest as _manifest

DEFAULT_THRESHOLD = _manifest.SETTINGS_DEFAULTS["content_id_threshold"]   # 0.85


def decide(matches, threshold=DEFAULT_THRESHOLD):
    """Entscheidet über einen Titel: -> (anchor | None, grund | None).

    - bester Treffer unter der Schwelle  -> (None, "no_identity_anchor")
    - zwei Treffer >= Schwelle mit VERSCHIEDENEM S/E -> (None, "conflicting_anchors")
    - sonst -> ({season, episode, confidence, method}, None). Pure. Wirft nie."""
    good = []
    for m in (matches or []):
        try:
            conf = float(m.get("confidence", 0))
            se = (int(m.get("season")), int(m.get("episode")))
        except Exception:
            continue
        if conf >= threshold:
            good.append((conf, se, m))
    if not good:
        return None, "no_identity_anchor"
    ses = {se for _, se, _ in good}
    if len(ses) > 1:
        return None, "conflicting_anchors"
    conf, se, m = max(good, key=lambda g: g[0])
    return {"season": se[0], "episode": se[1],
            "confidence": round(conf, 3),
            "method": str(m.get("method") or "content_id")}, None


def collect_anchors(keys, matcher, threshold=DEFAULT_THRESHOLD):
    """Wendet den Matcher auf alle Schlüssel (Playlists/MKVs) an.
    -> {"anchors": {key: anchor}, "reasons": {key: grund}, "raw": {key: matches}}
    Matcher-Fehler werden als 'kein Treffer' behandelt (nie raten). Wirft nie."""
    out = {"anchors": {}, "reasons": {}, "raw": {}}
    for key in (keys or []):
        try:
            matches = matcher(key) or []
        except Exception:
            matches = []
        out["raw"][key] = matches
        anchor, reason = decide(matches, threshold)
        if anchor:
            out["anchors"][key] = anchor
        else:
            out["reasons"][key] = reason
    return out


def matcher_from_json(source):
    """Matcher aus einer JSON-Datei oder einem Dict:
    {"00501.mpls": [{"season":1,"episode":1,"confidence":0.97,"method":"..."}]}
    Praktisch für Tests, Handbetrieb und den Import externer Ergebnisse
    (z. B. tvidentify-Ausgabe, vorab konvertiert)."""
    if isinstance(source, dict):
        data = source
    else:
        try:
            data = json.loads(Path(source).read_text(encoding="utf-8"))
        except Exception:
            data = {}
    if not isinstance(data, dict):
        data = {}

    def _match(key):
        return data.get(str(key)) or []
    return _match


def save_hits(collected, out_dir):
    """Artefakt `content_id_hits.json` (Contract §2). -> Pfad oder None."""
    try:
        p = Path(out_dir) / "content_id_hits.json"
        _manifest.atomic_write_text(
            p, json.dumps(collected, ensure_ascii=False, indent=2))
        return str(p)
    except Exception:
        return None
