# core/config.py  –  Konfigurationsverwaltung (ripper_config.ini)
import os
import sys
import json
from pathlib import Path

# Als gebündelte .exe (PyInstaller): Konfig/Daten NEBEN die .exe legen, damit
# alles portabel im selben Ordner bleibt. Sonst: ripper_py-Ordner.
if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent.parent
INI_FILE  = APP_DIR / "ripper_config.ini"
PROG_FILE = APP_DIR / "progress.json"
HIST_FILE = APP_DIR / "rip_history.json"
ORDER_FILE = APP_DIR / "disc_orders.json"   # gemerkte Episodenreihenfolge pro Disc
EXTRANAME_FILE = APP_DIR / "extra_names.json"  # selbst vergebene Extra-Namen pro Disc
SEEN_FILE  = APP_DIR / "seen_discs.json"     # schon bearbeitete Discs (Serie/Film + bestätigt?)
PRESETS_FILE = APP_DIR / "presets.json"          # benutzerdefinierte Profile (core/presets.py)
WATCH_STATE_FILE = APP_DIR / "watch_state.json"  # Zustand des Watch-Folders (core/watchfolder.py)
LOG_FILE  = APP_DIR / "startup_log.txt"
ERR_FILE  = APP_DIR / "error.log"

DEFAULTS = {
    "OutputFolder":  "",
    "TmdbApiKey":    "",
    "EpPerDisc":     "6",
    "FolderFormat":  "Jellyfin",
    "CustomPattern": "{name} ({year})/{name} ({year}).mkv",
    "Language":      "de",
    "Theme":         "auto",
    "UIScaling":     "100",
    "ReducedMotion": "0",
    "LastMode":      "Film",
    "LastStaffel":   "01",
    "LastEp":        "1",
    "LastDisc":      "1",
    "MakeMKVPath":   "",
    "MkvMergePath":  "",
    "MkvPropPath":   "",
    "FfmpegPath":    "",
    "AutoEject":     "0",
    "AutoStart":     "1",
    "QueueMode":     "0",
    "ExtractSrt":    "0",
    "CheckUpdates":  "1",
    "BetaKey":       "",
    "UseBdplOrder":  "1",
    "RipSpecials":   "0",
    "MkvMatchPath":  "",
    "SkipExisting":  "1",
    "NotifySound":   "1",
    "GoogleApiKey":       "",
    "GithubToken":        "",   # für Direkt-Upload von TheDiscDb-Beiträgen (verschlüsselt)
    "TvIdentify":         "0",
    "TvIdentifyCmd":      "",
    "TvIdentifyModel":    "gemini-flash-latest",  # Alias: zeigt immer aufs aktuelle Flash-Modell
    "TvIdentifyProvider": "google",
    "TvIdentifyOcr":      "tesseract",
    "ForceSubFlag":   "1",
    "PgsToSrtCmd":    "",
    "AudioCleanup":   "1",
    "PreferAudioLang": "de,ger,deu,en,eng,ja,jpn",
    "DeepVerify":     "0",
    "UnattendedMode": "0",
    "NotifyApprise":   "",
    "HandBrakePath":   "",
    "TranscodeCodec":  "x265",
    "TranscodeQuality": "22",
    "TranscodePreset": "medium",
    "TranscodeReplace": "0",
    "AutoTranscode":   "0",
    "AutoNormalize":   "0",
    # ── GPU-Encoding (core/transcode.py) ────────────────────────────────────
    # TranscodeCodec akzeptiert jetzt zusaetzlich Hardware-Encoder:
    #   hevc_nvenc | av1_nvenc | h264_nvenc | hevc_qsv | av1_qsv | hevc_vce
    # NVIDIA-Beispiel: hevc_nvenc kann deutlich schneller als x265 sein.
    # ── Jellyfin-Sofortscan (core/jellyfin.py) ──────────────────────────────
    "JellyfinEnabled":  "0",
    "JellyfinUrl":      "",
    "JellyfinApiKey":   "",
    "JellyfinScanMode": "global",
    "JellyfinPathMap":  "",
    # ── Untertitel-Download (core/subtitles_dl.py) ──────────────────────────
    "SubDownload":      "0",
    "SubLangs":         "de,en",
    "SubProvider":      "opensubtitlescom",
    "SubUser":          "",
    "SubPass":          "",
    "SubApiKey":        "",
    "SubliminalPath":   "",
    # ── Watch-Folder (core/watchfolder.py) ──────────────────────────────────
    "WatchEnabled":     "0",
    "WatchFolder":      "",
    "WatchStableSecs":  "30",
    # ── Reihenfolge / Kapitel-Split (core/segments.py, chapter_split.py) ─────
    "SegmentOrder":     "1",
    "AutoChapterSplit": "0",
    # ── TheDiscDb-Community-Mapping (core/discdb.py) ─────────────────────────
    "DiscDbEnabled":    "1",
    # ── Details-Panel: abgewaehlte Metadaten-Felder (Komma-Liste) ────────────
    "MetaExclude":      "",
    # ── ISO-Quellen automatisch in Windows bereitstellen (core/isomount.py) ──
    # Noetig, damit die Reihenfolge-Stimmen (Play-All/Marken/Kapitel/bdpl/…)
    # bei direkt gescannten ISOs die BDMV-Struktur lesen koennen.
    "AutoMountIso":     "1",
    # ── Laufwerks-Tempo (MakeMKV app_DriveSpeed) ────────────────────────────
    # Leer = Maximum (Standard, schnellste Discs). Fuer schwache externe USB-
    # Laufwerke oder zerkratzte Discs schonender: "0=8" (~2x), "0=16" (~4x).
    # Beeinflusst NUR die Lese-Zuverlaessigkeit, nie die 1:1-Daten.
    "RipSpeed":         "",
    # ── Profile / Presets (core/presets.py) ─────────────────────────────────
    "LastPreset":       "",
}


# ── Robustheit & Sicherheit ───────────────────────────────────────────────────

def atomic_write_text(path, text: str) -> None:
    """ATOMARES Schreiben: erst in eine tmp-Datei im selben Ordner, dann per
    os.replace (atomar auf NTFS) an den Zielort. Ein Absturz/Stromausfall
    mitten im Schreiben kann so nie mehr eine halbe Config/Datenbank
    hinterlassen. Wirft nie und hat bewusst keinen Rueckgabewert."""
    import os
    import tempfile
    tmp = None
    try:
        p = Path(str(path))
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp",
                                   dir=str(p.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, str(p))
        finally:
            try:
                if tmp and os.path.exists(tmp):
                    os.unlink(tmp)
            except Exception:
                pass
    except Exception:
        pass


# Konfig-Schluessel, die GEHEIMNISSE enthalten: werden mit Windows-DPAPI an
# das Benutzerkonto gebunden verschluesselt gespeichert ("enc:" + Base64).
# Ohne DPAPI (Nicht-Windows/Fehler) wird niemals auf Klartext zurueckgefallen.
SECRET_KEYS = ("TmdbApiKey", "GoogleApiKey", "GithubToken", "BetaKey",
               "JellyfinApiKey", "SubPass", "SubApiKey", "NotifyApprise")
_ENC_PREFIX = "enc:"


def _dpapi(data: bytes, decrypt: bool) -> bytes | None:
    """CryptProtectData/CryptUnprotectData via ctypes (stdlib, ohne Zusatz-
    pakete). None bei jedem Problem."""
    try:
        import ctypes
        import ctypes.wintypes as wt

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wt.DWORD),
                        ("pbData", ctypes.POINTER(ctypes.c_char))]

        buf_in = ctypes.create_string_buffer(data, len(data))
        blob_in = BLOB(len(data), ctypes.cast(buf_in,
                                              ctypes.POINTER(ctypes.c_char)))
        blob_out = BLOB()
        fn = (ctypes.windll.crypt32.CryptUnprotectData if decrypt
              else ctypes.windll.crypt32.CryptProtectData)
        ok = fn(ctypes.byref(blob_in), None, None, None, None,
                0x01,  # CRYPTPROTECT_UI_FORBIDDEN
                ctypes.byref(blob_out))
        if not ok:
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    except Exception:
        return None


def encrypt_secret(value: str) -> str | None:
    """Klartext -> "enc:<base64>" (DPAPI, an dieses Windows-Konto gebunden).
    None bei jedem Verschluesselungsfehler; Klartext wird nie zurueckgegeben."""
    try:
        v = str(value or "")
        if not v or v.startswith(_ENC_PREFIX):
            return v
        import base64
        enc = _dpapi(v.encode("utf-8"), decrypt=False)
        if enc:
            return _ENC_PREFIX + base64.b64encode(enc).decode("ascii")
        return None
    except Exception:
        return None


def decrypt_secret(value: str) -> str:
    """"enc:<base64>" -> Klartext. Unverschluesselte Werte unveraendert;
    fehlgeschlagene Entschluesselung (fremdes Konto) -> ""."""
    try:
        v = str(value or "")
        if not v.startswith(_ENC_PREFIX):
            return v
        import base64
        raw = base64.b64decode(v[len(_ENC_PREFIX):].encode("ascii"))
        dec = _dpapi(raw, decrypt=True)
        return dec.decode("utf-8", errors="replace") if dec else ""
    except Exception:
        return ""


def load_config():
    cfg = dict(DEFAULTS)
    try:
        if INI_FILE.exists():
            for line in INI_FILE.read_text(
                    encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, _, v = line.partition("=")
                    cfg[k.strip()] = v.strip()
        # Geheimnisse transparent entschluesseln
        # (Migration: Klartext bleibt lesbar).
        for k in SECRET_KEYS:
            if k in cfg:
                cfg[k] = decrypt_secret(cfg[k])
        # Selbstheilung: von Google abgeschaltete Gemini-Versionsnamen auf den
        # aktuellen Alias ziehen (sonst 404 "no longer available", D-013).
        _DEAD_GEMINI = {
            "gemini-2.5-flash", "gemini-1.5-flash", "gemini-2.0-flash",
            "gemini-pro", "gemini-1.5-pro",
        }
        if cfg.get("TvIdentifyModel", "") in _DEAD_GEMINI:
            cfg["TvIdentifyModel"] = "gemini-flash-latest"
    except Exception:
        # Eine gesperrte/kaputte INI darf den Programmstart nie verhindern.
        # Lieber sichere Defaults als teilweise gelesene oder geratene Werte.
        return dict(DEFAULTS)
    return cfg


def save_config(cfg) -> bool:
    """Schreibt die INI atomar und bestaetigt den exakten Read-back.

    ``atomic_write_text`` hat absichtlich keinen Erfolgs-Rueckgabewert. Diese
    Schicht meldet Erfolg daher erst, wenn die publizierte Datei bytegenau dem
    serialisierten Inhalt entspricht. Wirft nie.
    """
    try:
        out = dict(cfg)
        # Fail closed: Wenn auch nur ein Geheimnis nicht per DPAPI
        # verschluesselt werden kann, bleibt die bisherige INI unangetastet.
        for k in SECRET_KEYS:
            if out.get(k):
                encrypted = encrypt_secret(out[k])
                if (encrypted is None or
                        not encrypted.startswith(_ENC_PREFIX)):
                    return False
                out[k] = encrypted
        lines = [k + "=" + str(v) for k, v in out.items()]
        content = "\n".join(lines) + "\n"
        atomic_write_text(INI_FILE, content)
        return (INI_FILE.is_file()
                and INI_FILE.read_text(encoding="utf-8") == content)
    except Exception:
        return False


_INVALID_PROGRESS_KEY = "_ultra_invalid_recovery_journal"


def load_progress_state() -> tuple[bool, bool, dict]:
    """Liefert ``(vorhanden, gueltig, daten)`` fuer das Recovery-Journal.

    Fehlend und vorhanden-aber-unlesbar sind absichtlich verschiedene
    Zustaende. Bei jedem I/O-/Parsefehler wird fail-closed ``vorhanden``
    gemeldet, damit weder ein neuer Rip noch ein Write den Anker verdraengt.
    Wirft nie.
    """
    try:
        path = Path(PROG_FILE)
        if not path.exists():
            return False, False, {}
        if not path.is_file() or path.stat().st_size > 1024 * 1024:
            return True, False, {}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data:
            return True, False, {}
        return True, True, data
    except Exception:
        return True, False, {}


def load_progress():
    """Kompatible Sicht; ein ungueltiges Journal bleibt bewusst truthy."""
    try:
        present, valid, data = load_progress_state()
        if not present:
            return {}
        if valid:
            return data
        return {_INVALID_PROGRESS_KEY: True}
    except Exception:
        return {_INVALID_PROGRESS_KEY: True}


def save_progress(data, *, expected=None):
    """Schreibt das Journal atomar, initial strikt ohne Clobber.

    Ohne ``expected`` wird der Zielname zuerst per O_EXCL reserviert. Ein schon
    vorhandenes (auch ungueltiges) Journal bleibt bytegenau unangetastet.
    Updates sind nur erlaubt, wenn der vorhandene gueltige Inhalt exakt
    ``expected`` entspricht. Read-back bestaetigt jeden Commit. Wirft nie.
    """
    fd = None
    try:
        if not isinstance(data, dict) or not data:
            return False
        content = json.dumps(data, ensure_ascii=False, indent=2)
        path = Path(PROG_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        if expected is None:
            try:
                fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                             0o600)
            except Exception:
                return False
            os.close(fd)
            fd = None
        else:
            present, valid, current = load_progress_state()
            if (not present or not valid or not isinstance(expected, dict)
                    or current != expected):
                return False
        atomic_write_text(path, content)
        present, valid, current = load_progress_state()
        return bool(present and valid and current == data)
    except Exception:
        return False
    finally:
        try:
            if fd is not None:
                os.close(fd)
        except Exception:
            pass


def clear_progress():
    """Entfernt das Journal und meldet, ob es danach wirklich weg ist."""
    try:
        if PROG_FILE.exists():
            PROG_FILE.unlink()
        return not PROG_FILE.exists()
    except Exception:
        return False


def load_disc_orders_state() -> tuple[bool, bool, dict]:
    """Return ``(present, valid, data)`` without conflating corruption/absence."""
    try:
        if not ORDER_FILE.exists():
            return False, True, {}
        d = json.loads(ORDER_FILE.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            return True, False, {}
        return True, True, d
    except Exception:
        return True, False, {}


def load_disc_orders():
    """Gemerkte Episodenreihenfolgen pro Disc (legacy convenience loader)."""
    try:
        _present, valid, data = load_disc_orders_state()
        return data if valid else {}
    except Exception:
        return {}


def save_disc_orders(data):
    try:
        atomic_write_text(ORDER_FILE,
                          json.dumps(data, ensure_ascii=False, indent=2))
    except Exception:
        pass


def load_extra_names():
    """Selbst vergebene Extra-Namen pro Disc: Signatur -> {mpls-Nummer: Name}.
    z. B. {'Example|31,32,…': {'91': 'Making-of', '92': 'Deleted Scenes'}}."""
    try:
        if EXTRANAME_FILE.exists():
            d = json.loads(EXTRANAME_FILE.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
    except Exception:
        pass
    return {}


def save_extra_names(data):
    try:
        atomic_write_text(EXTRANAME_FILE,
                          json.dumps(data, ensure_ascii=False, indent=2))
    except Exception:
        pass


def load_seen_discs():
    """Schon bearbeitete Discs: Signatur -> {title, type, disc_name, first_seen,
    last_seen, human_confirmed}. Liegt neben dem Programm (seen_discs.json)."""
    try:
        if SEEN_FILE.exists():
            d = json.loads(SEEN_FILE.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
    except Exception:
        pass
    return {}


def save_seen_discs(data):
    try:
        atomic_write_text(SEEN_FILE,
                          json.dumps(data, ensure_ascii=False, indent=2))
    except Exception:
        pass


def record_seen_disc(signature, *, title="", disc_type="", disc_name="",
                     human_confirmed=None):
    """Trägt eine Disc als „gesehen/bearbeitet" ein bzw. aktualisiert sie.
    human_confirmed=True setzt die Bestätigung (wird NIE zurückgestuft);
    None lässt sie unverändert. Liefert den (aktualisierten) Eintrag. Wirft nie."""
    import datetime
    try:
        sig = str(signature or "").strip()
        if not sig:
            return {}
        d = load_seen_discs()
        now = datetime.date.today().isoformat()
        e = d.get(sig) or {"first_seen": now, "human_confirmed": False}
        if title:
            e["title"] = title
        if disc_type:
            e["type"] = disc_type
        if disc_name:
            e["disc_name"] = disc_name
        e["last_seen"] = now
        if human_confirmed:
            e["human_confirmed"] = True
        d[sig] = e
        save_seen_discs(d)
        return e
    except Exception:
        return {}


def load_history():
    try:
        if HIST_FILE.exists():
            data = json.loads(HIST_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def append_history(entry):
    """Fuegt einen strukturierten Eintrag hinzu; wirft nie."""
    try:
        if not isinstance(entry, dict):
            return
        hist = load_history()
        hist.append(dict(entry))
        if len(hist) > 500:
            hist = hist[-500:]
        atomic_write_text(HIST_FILE,
                          json.dumps(hist, ensure_ascii=False, indent=2))
    except Exception:
        pass


def _trim_log(path, max_bytes: int = 512 * 1024, keep_lines: int = 400):
    """Haelt Append-Logs klein: waechst eine Log-Datei ueber max_bytes,
    bleiben nur die letzten keep_lines Zeilen stehen (History ist bereits
    auf 500 Eintraege gekappt – Logs sollen ebenso nicht ewig wachsen).
    Wirft nie."""
    try:
        import os
        if os.path.getsize(path) <= max_bytes:
            return
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()[-keep_lines:]
        atomic_write_text(path, "".join(lines))
    except Exception:
        pass


def log_startup(msg):
    from datetime import datetime
    ts = datetime.now().strftime("[%d.%m.%Y %H:%M:%S]")
    try:
        _trim_log(LOG_FILE)
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(ts + " " + msg + "\n")
    except Exception:
        pass


def log_error(msg):
    from datetime import datetime
    ts = datetime.now().strftime("[%d.%m.%Y %H:%M:%S]")
    try:
        _trim_log(ERR_FILE)
        with open(ERR_FILE, "a", encoding="utf-8") as fh:
            fh.write(ts + " " + msg + "\n")
    except Exception:
        pass
