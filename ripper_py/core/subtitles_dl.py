# core/subtitles_dl.py
"""
Fehlende Untertitel als **Text-SRT** nachladen  —  inhaltsbasiert per Datei-Hash
über **subliminal** (nicht per Dateiname-Raten). Ergänzt die Bild-Untertitel
(PGS) der Disc um durchsuchbare Text-Untertitel in weiteren Sprachen.

Warum Hash: subliminal bildet einen Hash über den *Inhalt* der Datei und fragt
damit OpenSubtitles ab – funktioniert also auch bei frisch geripten, beliebig
benannten Dateien. (Provider: ``opensubtitlescom``.)

Ablauf des Komfort-Wrappers ``download_missing``:
  1. vorhandene Untertitel-Sprachen der MKV lesen (mkvmerge -J),
  2. gegen die Wunschsprachen abgleichen → nur **fehlende** laden,
  3. subliminal je fehlender Sprache aufrufen.

Die *Bauer/Parser* sind rein und testbar; nur die dünnen Runner rufen mkvmerge
bzw. subliminal auf. Wirft nie nach außen.

Konfig-Keys (siehe config.py):
  SubDownload 0|1 · SubLangs (z.B. "de,en") · SubProvider · SubUser · SubPass ·
  SubApiKey · SubliminalPath
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

_CNW = 0x08000000 if os.name == "nt" else 0


# ── Programm finden ───────────────────────────────────────────────────────────

def find_subliminal(cfg_path=""):
    """Findet die subliminal-Aufrufform. Liefert eine Befehls-Präfixliste, z.B.
    ``["subliminal"]`` oder ``[python, "-m", "subliminal"]``. Leer, wenn nichts
    gefunden. Wirft nie."""
    if cfg_path:
        p = str(cfg_path).strip()
        if p and (os.path.exists(p) or shutil.which(p)):
            return [p]
    w = shutil.which("subliminal")
    if w:
        return [w]
    # Fallback: als Python-Modul (funktioniert, wenn `pip install subliminal` lief).
    import sys
    return [sys.executable, "-m", "subliminal"]


# ── Sprachlogik (pure) ────────────────────────────────────────────────────────

def parse_langs(text):
    """Sprachliste aus Text (Komma/Semikolon/Leerzeichen). Pure.
    Beispiel: ``"de, en"`` → ``["de", "en"]``."""
    parts = re.split(r"[\s,;]+", str(text or "").strip())
    return [p for p in parts if p]


def _norm_lang(lang):
    """Normalisiert auf 2-Buchstaben-Basis, mappt gängige 3-Buchstaben-Codes.
    Pure."""
    l = (lang or "").lower().split("-")[0].strip()
    three_to_two = {"ger": "de", "deu": "de", "eng": "en", "fre": "fr",
                    "fra": "fr", "spa": "es", "ita": "it", "jpn": "ja",
                    "dut": "nl", "nld": "nl", "por": "pt", "rus": "ru"}
    return three_to_two.get(l, l)


def existing_sub_langs(tracks):
    """Menge vorhandener Untertitel-Sprachen (normalisiert) aus geparsten Tracks
    (Dicts mit 'type'=='subtitles' und 'lang'). Pure."""
    out = set()
    for t in (tracks or []):
        if t.get("type") == "subtitles":
            out.add(_norm_lang(t.get("lang")))
    return out


def missing_langs(wanted, existing):
    """Wunschsprachen, die (normalisiert) noch nicht vorhanden sind – Reihenfolge
    erhalten, ohne Duplikate. Pure."""
    ex = {_norm_lang(x) for x in existing}
    seen, out = set(), []
    for w in wanted:
        n = _norm_lang(w)
        if n and n not in ex and n not in seen:
            seen.add(n)
            out.append(w)      # Original-Schreibweise für subliminal behalten
    return out


# ── Befehlsbau / Parser (pure) ────────────────────────────────────────────────

def build_subliminal_cmd(prefix, video, langs, *, provider="", directory=None,
                         hearing_impaired=False, encoding="utf-8", extra=None):
    """Baut den subliminal-Download-Befehl. Pure.

    ``subliminal download -l de -l en [-p opensubtitlescom] [-e utf-8] video.mkv``"""
    cmd = list(prefix) + ["download"]
    for l in langs:
        cmd += ["-l", str(l)]
    if provider:
        cmd += ["-p", str(provider)]
    if encoding:
        cmd += ["-e", str(encoding)]
    if hearing_impaired:
        cmd += ["--hearing-impaired"]
    if directory:
        cmd += ["-d", str(directory)]
    if extra:
        cmd += list(extra)
    cmd += [str(video)]
    return cmd


def build_env(base_env=None, *, provider="opensubtitlescom", username="",
              password="", api_key=""):
    """Ergänzt die Umgebungsvariablen für die subliminal-Provider-Zugangsdaten
    (subliminal 2.x liest diese aus der Umgebung). Pure – verändert base_env nicht.

    Für ``opensubtitlescom``: Benutzer/Passwort (+ optionaler API-Key)."""
    env = dict(base_env if base_env is not None else os.environ)
    p = (provider or "opensubtitlescom").upper().replace("-", "_")
    if username:
        env[f"SUBLIMINAL_PROVIDER_{p}_USERNAME"] = username
        env["OPENSUBTITLESCOM_USERNAME"] = username
    if password:
        env[f"SUBLIMINAL_PROVIDER_{p}_PASSWORD"] = password
        env["OPENSUBTITLESCOM_PASSWORD"] = password
    if api_key:
        env[f"SUBLIMINAL_PROVIDER_{p}_APIKEY"] = api_key
    return env


_DL_RE = re.compile(r"[Dd]ownloaded\s+(\d+)\s+subtitle")


def parse_downloaded_count(text):
    """Liest „Downloaded N subtitle(s)" aus der subliminal-Ausgabe. -1 wenn keine
    solche Zeile gefunden (unklar), sonst N≥0. Pure."""
    m = _DL_RE.search(text or "")
    if not m:
        return -1
    try:
        return int(m.group(1))
    except ValueError:
        return -1


# ── Dünne Runner ──────────────────────────────────────────────────────────────

def _read_sub_langs(video, mkvmerge, timeout=120):
    """Vorhandene Untertitel-Sprachen der MKV via postprocess.parse_tracks. Wirft
    nie; leere Menge bei Problemen."""
    try:
        from . import postprocess as pp
        raw = pp._mkvmerge_json(video, mkvmerge, timeout=timeout)
        return existing_sub_langs(pp.parse_tracks(raw))
    except Exception:
        return set()


def run_subliminal(cmd, env=None, *, timeout=600):
    """Führt subliminal aus. Liefert (ok, count, msg). count=-1 → unklar. Wirft nie."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env,
                           creationflags=_CNW)
    except FileNotFoundError:
        return False, 0, "subliminal nicht gefunden (pip install subliminal)"
    except Exception as e:
        return False, -1, f"{type(e).__name__}: {e}"
    out = (r.stdout or "") + "\n" + (r.stderr or "")
    n = parse_downloaded_count(out)
    if r.returncode == 0:
        return True, (n if n >= 0 else 0), (f"{n} Untertitel geladen" if n >= 0
                                            else "subliminal fertig")
    return False, (n if n >= 0 else -1), (r.stderr or out or f"Exit {r.returncode}")[-300:]


def download_missing(video, mkvmerge, wanted_langs, *, subliminal_path="",
                     provider="opensubtitlescom", username="", password="",
                     api_key="", directory=None, timeout=600):
    """Komfort-Wrapper: lädt nur die **fehlenden** Wunschsprachen für ``video``.
    Liefert (ok, count, msg). Wirft nie.

    - keine fehlenden Sprachen → (True, 0, "nichts fehlt")
    - subliminal fehlt         → (False, 0, hinweis)"""
    v = Path(str(video))
    if not v.exists():
        return False, 0, "Videodatei fehlt"
    wanted = parse_langs(wanted_langs) if isinstance(wanted_langs, str) else list(wanted_langs or [])
    if not wanted:
        return True, 0, "keine Wunschsprachen"
    have = _read_sub_langs(video, mkvmerge)
    todo = missing_langs(wanted, have)
    if not todo:
        return True, 0, "nichts fehlt"
    prefix = find_subliminal(subliminal_path)
    if not prefix:
        return False, 0, "subliminal nicht gefunden"
    cmd = build_subliminal_cmd(prefix, video, todo, provider=provider,
                               directory=directory)
    env = build_env(provider=provider, username=username, password=password,
                    api_key=api_key)
    return run_subliminal(cmd, env=env, timeout=timeout)


def download_after_rip(cfg, final_path, mkvmerge):
    """Liest die Untertitel-Konfig und lädt (falls aktiviert) fehlende Sprachen.
    Liefert (ok, count, msg) oder (None, 0, 'deaktiviert'). Wirft nie."""
    try:
        if str(cfg.get("SubDownload", "0")).strip() not in ("1", "true", "True"):
            return None, 0, "deaktiviert"
        return download_missing(
            final_path, mkvmerge, cfg.get("SubLangs", "de,en"),
            subliminal_path=cfg.get("SubliminalPath", ""),
            provider=cfg.get("SubProvider", "opensubtitlescom"),
            username=cfg.get("SubUser", ""),
            password=cfg.get("SubPass", ""),
            api_key=cfg.get("SubApiKey", ""))
    except Exception as e:
        return False, 0, f"{type(e).__name__}: {e}"
