# core/presets.py
"""
Profile / Presets  —  benannte Einstellungs-Sets, die auf die laufende Konfig
gelegt werden können (z.B. „UHD-Film verlustfrei", „Serie klein (NVENC)",
„Anime-JP", „Schnell & unbeaufsichtigt").

Ein Preset ist ein Dict aus **Konfig-Schlüssel → Wert** (Teilmenge der
``config.DEFAULTS``). ``apply_preset`` legt es über die aktuelle Konfig, ohne sie
zu mutieren. Unbekannte Schlüssel werden beim Validieren verworfen, damit ein
Preset nie „kaputte" Keys einschleust.

Reine Logik (validate/apply/diff) ist testbar; nur ``load_presets`` /
``save_presets`` berühren die Platte. Wirft nie nach außen.
"""

import json
from pathlib import Path


# UI-local preferences must never be imported through a rip preset.  A preset
# describes media processing, not the language in which controls are shown.
NON_PRESET_KEYS = frozenset({"Language"})


# ── Mitgelieferte Beispiel-Profile ────────────────────────────────────────────
# Nur sinnvolle, konservative Voreinstellungen – jederzeit im GUI überschreibbar.
# Die Namen sagen, WAS das Profil tut; PRESET_INFO liefert die Langbeschreibung.
BUILTIN_PRESETS = {
    "🎬 Film – Originalqualität (nichts verkleinern)": {
        "LastMode": "Film",
        "AutoTranscode": "0",          # Film bitgenau behalten
        "AutoNormalize": "0",
        "DeepVerify": "1",             # gründlicher Decode-Test lohnt bei großen Dateien
        "ForceSubFlag": "1",
        "PreferAudioLang": "de,ger,deu,en,eng",
    },
    "📺 Serie – platzsparend (GPU-komprimiert)": {
        "LastMode": "Serie",
        "AutoTranscode": "1",
        "TranscodeCodec": "hevc_nvenc",   # GPU-HEVC – schnell
        "TranscodeQuality": "24",
        "TranscodePreset": "slow",
        "TranscodeReplace": "0",
        "SkipExisting": "1",
    },
    "🎌 Anime – japanischer Ton + Untertitel": {
        "LastMode": "Anime",
        "PreferAudioLang": "ja,jpn,de,ger,deu,en,eng",
        "SubDownload": "1",
        "SubLangs": "de,en",
        "ForceSubFlag": "1",
    },
    "⚡ Vollautomatisch – ohne Nachfragen durchlaufen": {
        "UnattendedMode": "1",
        "AutoStart": "1",
        "AutoEject": "1",
        "SkipExisting": "1",
        "NotifySound": "1",
    },
}

# Alte Namen der mitgelieferten Profile -> neue Namen. Dadurch bleiben ein
# gemerktes "LastPreset" und alte Verweise nach der Umbenennung gueltig.
RENAMED_PRESETS = {
    "UHD-Film (verlustfrei)":     "🎬 Film – Originalqualität (nichts verkleinern)",
    "Serie klein (NVENC)":        "📺 Serie – platzsparend (GPU-komprimiert)",
    "Anime-JP":                   "🎌 Anime – japanischer Ton + Untertitel",
    "Schnell & unbeaufsichtigt":  "⚡ Vollautomatisch – ohne Nachfragen durchlaufen",
}

# Eine ehrliche Kurzbeschreibung je Profil (fuer Log + Anzeige unter der Auswahl).
PRESET_INFO = {
    "🎬 Film – Originalqualität (nichts verkleinern)":
        "Film-Modus · 1:1 ohne Komprimieren · gründlicher Prüf-Test nach dem "
        "Rip · erzwungene Untertitel markieren · Deutsch vor Englisch.",
    "📺 Serie – platzsparend (GPU-komprimiert)":
        "Serien-Modus · nach dem Rip automatisch per Grafikkarte zu HEVC "
        "verkleinern (Original bleibt daneben liegen) · schon vorhandene "
        "Folgen überspringen.",
    "🎌 Anime – japanischer Ton + Untertitel":
        "Anime-Modus · japanische Tonspur zuerst · fehlende deutsche/"
        "englische Untertitel automatisch nachladen · erzwungene Untertitel "
        "markieren.",
    "⚡ Vollautomatisch – ohne Nachfragen durchlaufen":
        "Keine Dialoge (unbeaufsichtigt) · startet selbst · wirft die Disc am "
        "Ende aus · überspringt Vorhandenes · Hinweiston, wenn fertig.",
}


def resolve_name(name) -> str:
    """Loest alte (umbenannte) Profilnamen auf den aktuellen Namen auf. Pure."""
    n = str(name or "").strip()
    return RENAMED_PRESETS.get(n, n)


def describe_preset(name) -> str:
    """Kurzbeschreibung eines mitgelieferten Profils ('' wenn unbekannt). Pure."""
    return PRESET_INFO.get(resolve_name(name), "")


# ── Bekannte Schlüssel ────────────────────────────────────────────────────────

def _config_mod():
    """Holt das config-Modul in BEIDEN Importkontexten: als Paket
    (``ripper_py.core.presets``) UND top-level geladen (Tests/Skripte laden
    core-Module direkt via sys.path). Nur so bleibt die known_keys-Whitelist
    auch top-level aktiv. Wirft ImportError, wenn beides scheitert."""
    try:
        from . import config
        return config
    except ImportError:
        import config
        return config


def known_keys():
    """Menge gültiger Konfig-Schlüssel (aus ``config.DEFAULTS``). Leere Menge,
    falls config nicht importierbar ist (dann wird nicht gefiltert). Wirft nie."""
    try:
        return set(_config_mod().DEFAULTS.keys()) - set(NON_PRESET_KEYS)
    except Exception:
        return set()


# ── Validierung / Anwendung (pure) ────────────────────────────────────────────

def validate_preset(preset, allowed=None):
    """Behält nur erlaubte Schlüssel und wandelt Werte in Strings. Pure.

    ``allowed=None`` nutzt ``known_keys()``; nur wenn diese Ermittlung
    fehlschlägt (leere Menge), wird kompatibel nicht gefiltert. Eine explizit
    übergebene leere Menge erlaubt dagegen keinen Schlüssel."""
    if allowed is None:
        allowed = known_keys() - set(NON_PRESET_KEYS)
        filter_keys = bool(allowed)
    else:
        allowed = set(allowed) - set(NON_PRESET_KEYS)
        filter_keys = True
    out = {}
    for k, v in (preset or {}).items():
        if k in NON_PRESET_KEYS:
            continue
        if filter_keys and k not in allowed:
            continue
        out[str(k)] = str(v)
    return out


def apply_preset(cfg, preset, allowed=None):
    """Legt ``preset`` über ``cfg`` und liefert eine **neue** Konfig. Mutiert cfg
    nicht. Pure."""
    new = dict(cfg or {})
    new.update(validate_preset(preset, allowed))
    return new


def current_as_preset(cfg, base=None, keys=None):
    """Bildet aus der aktuellen Konfig ein Preset: nur Schlüssel, die vom
    Default (``base``) abweichen (oder – falls ``keys`` gegeben – genau diese).
    Pure."""
    if base is None:
        try:
            base = _config_mod().DEFAULTS
        except Exception:
            base = {}
    if keys is not None:
        return {
            k: str(cfg.get(k, ""))
            for k in keys
            if k in cfg and k not in NON_PRESET_KEYS}
    out = {}
    for k, v in (cfg or {}).items():
        if k in NON_PRESET_KEYS:
            continue
        if str(base.get(k, None)) != str(v):
            out[k] = str(v)
    return out


# ── Speicher (Dict aus Namen → Preset) ────────────────────────────────────────

def merged(store):
    """Kombiniert mitgelieferte und benutzerdefinierte Profile (benutzerdefinierte
    haben Vorrang bei Namensgleichheit). Pure."""
    out = dict(BUILTIN_PRESETS)
    out.update(store or {})
    return out


def list_presets(store):
    """Sortierte Namensliste (inkl. mitgelieferter). Pure."""
    return sorted(merged(store).keys())


def get_preset(store, name):
    """Preset nach Name (inkl. mitgelieferter) oder ``None``. Alte Namen der
    mitgelieferten Profile werden aufgeloest (RENAMED_PRESETS). Pure."""
    m = merged(store)
    return m.get(str(name or "")) or m.get(resolve_name(name))


def upsert_preset(store, name, preset, allowed=None):
    """Fügt ein benutzerdefiniertes Preset hinzu/überschreibt es. Liefert einen
    **neuen** Store. Pure."""
    store = dict(store or {})
    nm = str(name or "").strip()
    if nm:
        store[nm] = validate_preset(preset, allowed)
    return store


def delete_preset(store, name):
    """Entfernt ein benutzerdefiniertes Preset (mitgelieferte bleiben). Liefert
    einen neuen Store. Pure."""
    store = dict(store or {})
    store.pop(name, None)
    return store


# ── Persistenz (dünn) ─────────────────────────────────────────────────────────

def load_presets(path):
    """Lädt den Benutzer-Store (JSON: {name: {key: value}}). Leeres Dict bei
    Fehler/Nichtexistenz. Wirft nie."""
    try:
        p = Path(str(path))
        if not p.exists():
            return {}
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return {str(k): validate_preset(v) for k, v in data.items()
                if isinstance(v, dict)}
    except Exception:
        return {}


def save_presets(path, store):
    """Speichert den Benutzer-Store als JSON (ATOMAR). Liefert True/False.
    Wirft nie."""
    try:
        _config_mod().atomic_write_text(
            path, json.dumps(store or {}, ensure_ascii=False, indent=2))
        return True   # atomic_write_text gibt nichts zurueck -> Erfolg explizit
    except Exception:
        return False
