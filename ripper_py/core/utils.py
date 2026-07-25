# core/utils.py  –  Hilfsfunktionen (aus ripper.ps1 portiert)
import re
import os
import shutil
from pathlib import Path, PurePosixPath, PureWindowsPath

# Audio-Codec-Priorität (Index 0 = höchste Priorität)
AUDIO_PRIO = [
    "TRUEHD", "DTS-HD MA", "DTS-HD", "DTS-MA", "LPCM",
    "DTS", "EAC3", "AC3", "AAC", "MP3", "VORBIS", "OPUS",
]

# Sprachcodes Deutsch
GERMAN_CODES = {"deu", "ger", "de"}
ENGLISH_CODES = {"eng", "en"}
JAPANESE_CODES = {"jpn", "ja"}


def get_audio_prio(codec: str) -> int:
    """Gibt Codec-Priorität zurück (0 = beste). Unbekannte Codecs -> 99."""
    u = codec.upper()
    for i, p in enumerate(AUDIO_PRIO):
        if p in u:
            return i
    return 99


def detect_disc_number(disc_name: str) -> int | None:
    """
    Erkennt die Disc-Nummer aus dem Disc-Namen.
    Beispiele: NARUTO_DISC_2 → 2, BLEACH_BD3 → 3, ONE_PIECE_D04 → 4
    Gibt None zurück wenn nichts gefunden.
    """
    if not disc_name:
        return None
    s = disc_name.lower()
    patterns = [
        r'(?:disc|disk)[\s_\-]*0*(\d+)',     # DISC_2, DISK2
        r'(?:volume|vol)[\s_\-]*0*(\d+)',     # Vol2, Volume 3 (Anime-Volumes) -> Disc
        r'(?:bd|dvd)[\s_\-]*0*(\d+)',         # BD2, DVD_3
        r'(?<![a-z])(?:part|p)[\s_\-]*0*(\d+)',  # Part 1 / P1 (Anime-Cours) -> Teil = Disc
        r'(?<![a-z])d[\s_\-]*0*(\d+)',        # D04 (eigenständiges D, nicht in Woertern wie 'Devil')
        r'\d+\s*[-]\s*0*(\d+)\s*$',            # Staffel-Disc-Kurzform "2-1" -> Disc 1
        r'_0*(\d+)(?:_|$)',                    # _2_, _02
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 30:
                return n
    return None


def strip_disc_markers(name: str) -> str:
    """Entfernt Staffel-/Disc-/Format-Marker am ENDE eines Namens (wiederholt)."""
    if not name:
        return name
    # Disc-Labels nutzen '_' und '.' als Trenner
    # (z. B. EXAMPLE_SERIES_S4_D3).
    # Erst zu Leerzeichen machen, sonst stehen Marker nicht am Wortende und
    # bleiben stehen ("EXAMPLE_SERIES_S4_"). Danach greifen die Muster sauber.
    name = name.replace("_", " ").replace(".", " ")
    # Marken-/Sonderzeichen entfernen: "Blu-ray™" endet sonst NICHT auf
    # "Blu-ray", und weil alle Muster nur am NAMENSENDE greifen, blockiert
    # ein einziges ™ die komplette Bereinigung blockieren kann.
    name = re.sub(r"[™®©]", " ", name)
    name = re.sub(r"\s{2,}", " ", name).strip()
    pattern = (
        r'(?i)\s*(?:'
        r'(?:Season|Staffel|S)\s*\d+\s*(?:Disc|D)\s*\d+'
        r'|(?:Disc|D)\s*\d+'
        # deutsche Sammel-Floskeln: "Die komplette 1. Staffel", "komplette Serie"
        r'|(?:die\s+)?komplette[ns]?\s+(?:\d+\s*\.?\s*)?(?:staffel|serie|season)'
        r'|(?:die\s+)?komplette[ns]?\s+(?:erste|zweite|dritte|vierte|fünfte|sechste|siebte|achte)\s+staffel'
        r'|\d+\s*\.?\s*(?:staffel|season)'            # "1. Staffel" (Zahl vor Wort)
        r'|(?:the\s+)?complete\s+(?:\w+\s+)?(?:season|series)'
        r'|complete\s+(?:season|series)'
        r'|(?:Season|Staffel|S)\s*\d+'
        r'|S\d+D\d+'
        r'|\d+\s*-\s*\d+'   # Staffel-Disc-Kurzform wie "2-1"
        r'|BD\d*|4K|UHD|ULTRA\s+HD|BLU-?RAY|BLURAY|DVD'
        # Verpackungs-/Editions-Woerter deutscher Veroeffentlichungen
        r'|STEELBOOK|MEDIABOOK|DIGIPAK'
        r"|(?:LIMITED|SPECIAL|COLLECTOR'?S)\s+EDITION"
        r'|P\s*\d+'       # Part 1, P1
        r')\s*$'
    )
    # Trenner, die nach dem Entfernen eines Markers hängen bleiben können
    # (z. B. "Example Series - Season 1 Disc 1" -> "Example Series").
    sep_chars = " -–—:·|_.\t"
    prev = None
    while name != prev:
        prev = name
        name = re.sub(pattern, "", name)
        name = name.strip(sep_chars)
    return name


def _is_placeholder_title(name: str) -> bool:
    """True, wenn ein META-Titel nur ein generischer Platzhalter ist (z. B.
    „Blu-ray", „BD-ROM", „Disc", „Untitled") – solche Namen taugen NICHT als
    Serientitel; dann ist das Volume-Label besser. Pure, wirft nie."""
    try:
        s = re.sub(r"[^a-z0-9]", "", str(name or "").lower())
        if len(s) < 2:
            return True
        return s in {
            "bluray", "bluraydisc", "bd", "bdrom", "bdr", "uhd", "uhdbluray",
            "4k", "4kultrahd", "ultrahd", "dvd", "dvdrom", "dvdvideo",
            "disc", "disk", "untitled", "unknown", "novolumelabel",
            "video", "bdvideo", "avchd", "cdrom",
        }
    except Exception:
        return False


def read_bdmt_title(root) -> str:
    """Offizieller Disc-Titel aus der Disc-Library (BDMV\\META\\DL\\bdmt_*.xml).

    Moderne Blu-rays tragen dort ihren Anzeigenamen (z. B. „Example Series
    S2 P1") – meist deutlich sauberer als das Volume-Label (echte Groß-/
    Kleinschreibung, Staffel-Angabe). Bevorzugt deutsch, dann englisch.
    GENERISCHE Platzhalter („Blu-ray", „Disc" …) werden verworfen – dann ist
    das Volume-Label besser (z. B. EXAMPLE_SERIES_S1_D4, wo META nur
    „Blu-ray" liefert). Liefert "" bei jedem Problem. Wirft nie."""
    try:
        from pathlib import Path as _P
        meta = _P(str(root)) / "BDMV" / "META" / "DL"
        if not meta.is_dir():
            return ""
        files = list(meta.glob("bdmt_*.xml"))

        def _prio(p):
            n = p.name.lower()
            return (0 if ("deu" in n or "ger" in n)
                    else 1 if "eng" in n else 2, n)

        for f in sorted(files, key=_prio):
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            m = re.search(r"<di:name>\s*(.*?)\s*</di:name>", text, re.S)
            if m:
                name = re.sub(r"\s+", " ", m.group(1)).strip()
                if name and not _is_placeholder_title(name):
                    return name
        return ""
    except Exception:
        return ""


def detect_season_number(disc_name: str) -> int | None:
    """
    Erkennt die Staffel-/Season-Nummer aus dem Disc-Namen.
    Beispiele: 'Example Series - Season 1 Disc 1' → 1,
    'EXAMPLE_SERIES_S4_D3' → 4,
    'Staffel 02' → 2. Gibt None zurück wenn nichts gefunden.
    """
    if not disc_name:
        return None
    s = disc_name.lower()
    # 1) Explizite Wörter bevorzugen (vermeidet Verwechslung mit Disc-Nr)
    m = re.search(r'(?:season|staffel)[\s_\-]*0*(\d+)', s)
    if not m:
        # 1b) Deutsche Reihenfolge "1. Staffel" / "2 Staffel" (Zahl VOR dem Wort)
        m = re.search(r'(\d+)\s*\.?\s*(?:staffel|season)', s)
    if not m:
        # 1c) Deutsche Ordinalzahlen "erste/zweite … Staffel"
        _ord = {"erste": 1, "zweite": 2, "dritte": 3, "vierte": 4, "fünfte": 5,
                "fuenfte": 5, "sechste": 6, "siebte": 7, "achte": 8, "neunte": 9,
                "zehnte": 10}
        mo = re.search(r'(erste|zweite|dritte|vierte|fünfte|fuenfte|sechste|'
                       r'siebte|achte|neunte|zehnte)\s+staffel', s)
        if mo:
            return _ord[mo.group(1)]
    if not m:
        # 2) Kurzform S1/S01 – nur als eigenstaendiges Token (nicht in Woertern,
        #    nicht direkt vor einem D = Disc, z.B. S4D3 -> Staffel 4)
        m = re.search(r'(?<![a-z0-9])s[\s_\-]*0*(\d+)', s)
    if not m:
        # 3) Kurzform "2-1" am Ende -> erste Zahl = Staffel
        m = re.search(r'(\d+)\s*-\s*\d+\s*$', s)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 50:
            return n
    return None


# Windows-reservierte Geraetenamen: als Dateiname illegal – AUCH mit
# Endung ("NUL.mkv" schlaegt fehl). Betrifft z.B. Episodentitel "Aux".
_WIN_RESERVED = ({"CON", "PRN", "AUX", "NUL"}
                 | {f"COM{i}" for i in range(1, 10)}
                 | {f"LPT{i}" for i in range(1, 10)})


def safe_filename(name: str, max_len: int = 140) -> str:
    """Macht einen Namen Windows-sicher: entfernt ungültige Zeichen und
    Steuerzeichen, entschärft reservierte Gerätenamen (CON, NUL, COM1…)
    und begrenzt die Länge (lange TMDB-Episodentitel)."""
    name = "".join(ch for ch in str(name) if ord(ch) >= 32)  # Steuerzeichen raus
    invalid = r'\/:*?"<>|'
    for c in invalid:
        name = name.replace(c, "")
    # Führende/abschließende Punkte und Leerzeichen entfernen
    name = name.strip(". ")
    # Reservierte Namen gelten fuer den Teil VOR dem ersten Punkt
    stem = name.split(".", 1)[0].strip()
    if stem.upper() in _WIN_RESERVED:
        name = "_" + name
    if len(name) > max_len:
        name = name[:max_len].rstrip(". ")
    return name or "Unbekannt"


def fit_path(p: Path, limit: int = 240) -> Path:
    """Hält den GESAMT-Pfad unter Windows' klassischer 260-Zeichen-Grenze,
    indem nur der Dateinamens-Stamm gekürzt wird (Endung bleibt).
    Serienname + Staffelordner + langer Episodentitel können die Grenze
    sonst reißen -> MakeMKV/move scheitern mit kryptischem Fehler."""
    try:
        s = str(p)
        if len(s) <= limit:
            return p
        suffix = p.suffix                       # ".mkv"
        room = limit - len(str(p.parent)) - 1 - len(suffix)
        stem = p.stem[:max(8, room)].rstrip(". ")
        return p.parent / (stem + suffix)
    except Exception:
        return p


def format_secs(secs: int) -> str:
    """Sekunden -> 'H:MM:SS' oder 'M:SS'."""
    secs = max(0, int(secs))
    h = secs // 3600
    m = (secs % 3600) // 60
    s = secs % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def dur_to_secs(dur: str) -> int:
    """'H:MM:SS' -> Sekunden."""
    m = re.match(r"(\d+):(\d+):(\d+)", dur)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    m2 = re.match(r"(\d+):(\d+)", dur)
    if m2:
        return int(m2.group(1)) * 60 + int(m2.group(2))
    return 0


def format_size(size_bytes: int) -> str:
    """Bytes -> lesbare Größe (GB/MB)."""
    if size_bytes <= 0:
        return "0 MB"
    gb = size_bytes / (1024 ** 3)
    if gb >= 1:
        return f"{gb:.1f} GB"
    mb = size_bytes / (1024 ** 2)
    return f"{mb:.0f} MB"


def _contained_custom_path(base: Path, rendered: str,
                           fallback: Path) -> Path:
    """Akzeptiert nur relative, Windows-taugliche Muster innerhalb von base.

    Die doppelte PurePath-Pruefung erkennt Windows-Traversal auch dann, wenn
    Tests oder Hilfsskripte auf einem anderen Betriebssystem laufen. Bei jedem
    Zweifel wird auf einen sicheren Standardpfad zurueckgefallen. Wirft nie.
    """
    try:
        raw = str(rendered or "").strip()
        if (not raw or raw.endswith(("/", "\\")) or "\0" in raw or
                any(ord(ch) < 32 for ch in raw)):
            return fit_path(fallback)

        for pure in (PureWindowsPath(raw), PurePosixPath(raw)):
            if (pure.is_absolute() or pure.anchor or pure.drive or pure.root or
                    any(part == ".." for part in pure.parts)):
                return fit_path(fallback)

        # Beide Separator-Arten akzeptieren, damit portable Benutzermuster
        # unter Windows genauso funktionieren wie in Tests auf anderen OS.
        normalised = raw.replace("\\", os.sep).replace("/", os.sep)
        relative = Path(normalised)
        if not relative.parts:
            return fit_path(fallback)
        # Literale Bestandteile muessen ebenso Windows-sicher sein wie die
        # bereits via safe_filename bereinigten Platzhalter. Das blockiert u.a.
        # NTFS-Alternate-Data-Streams (":"), reservierte Namen und ". ."-Tricks.
        for part in relative.parts:
            if part == ".." or safe_filename(part) != part:
                return fit_path(fallback)

        candidate = base / relative
        resolved_base = base.resolve(strict=False)
        resolved_candidate = candidate.resolve(strict=False)
        try:
            resolved_candidate.relative_to(resolved_base)
        except ValueError:
            return fit_path(fallback)
        return fit_path(candidate)
    except Exception:
        return fit_path(fallback)


def build_output_path(cfg: dict, name: str, year: str, season: int, ep: int,
                      ep_title: str, mode: str, is_extra: bool = False) -> Path:
    """Baut den Ausgabepfad; benutzerdefinierte Muster bleiben in OutputFolder.

    Unsichere/ungueltige CustomPattern-Werte fallen auf das konservative
    Jellyfin-Schema zurueck. Die Funktion wirft nie.
    """
    try:
        cfg = cfg if isinstance(cfg, dict) else {}
        base = Path(str(cfg.get("OutputFolder", "") or ""))
        fmt = str(cfg.get("FolderFormat", "Jellyfin") or "Jellyfin")
        s_name = safe_filename(name)
        s_year = safe_filename(year) if year else ""
        s_title = safe_filename(ep_title) if ep_title else ""

        if mode == "Film":
            default_folder = (base / f"{s_name} ({s_year})"
                              if s_year else base / s_name)
            default_name = (f"{s_name} ({s_year}).mkv"
                            if s_year else f"{s_name}.mkv")
            default_path = default_folder / default_name
            if fmt in ("Jellyfin", "Plex"):
                return fit_path(default_path)
            if fmt == "Kodi":
                return fit_path(base / s_name / f"{s_name}.mkv")
            pattern = str(cfg.get(
                "CustomPattern", "{name} ({year})/{name} ({year}).mkv") or "")
            rendered = pattern.replace("{name}", s_name).replace("{year}", s_year)
            return _contained_custom_path(base, rendered, default_path)

        # Serie / Anime
        if is_extra:
            extra_name = safe_filename(ep_title or f"Extra {int(ep):02d}")
            return fit_path(base / s_name / "Extras" / f"{extra_name}.mkv")

        season_n, episode_n = int(season), int(ep)
        ep_str = f"S{season_n:02d}E{episode_n:02d}"
        default_folder = base / s_name / f"Staffel {season_n:02d}"
        default_name = f"{ep_str} - {s_title}.mkv" if s_title else f"{ep_str}.mkv"
        default_path = default_folder / default_name
        if fmt in ("Jellyfin", "Plex"):
            return fit_path(default_path)
        if fmt == "Kodi":
            return fit_path(base / s_name / f"Season {season_n:02d}" /
                            f"{s_name} - {ep_str}.mkv")
        pattern = str(cfg.get(
            "CustomPattern", "{serie}/Staffel {s:02d}/{ep} - {titel}.mkv") or "")
        rendered = (pattern
                    .replace("{serie}", s_name)
                    .replace("{s:02d}", f"{season_n:02d}")
                    .replace("{ep}", ep_str)
                    .replace("{titel}", s_title))
        return _contained_custom_path(base, rendered, default_path)
    except Exception:
        try:
            base = Path(str((cfg or {}).get("OutputFolder", "") or ""))
            return fit_path(base / "Unbekannt.mkv")
        except Exception:
            return Path("Unbekannt.mkv")


def check_disk_space(path: Path, required_bytes: int) -> tuple[bool, int]:
    """Prueft freien Platz: ``free_bytes == -1`` bedeutet unbekannt.

    Fehler werden fail-closed als ``(False, -1)`` gemeldet, behalten aber den
    bisherigen Zwei-Tupel-Vertrag fuer alle Aufrufer. Wirft nie.
    """
    try:
        required = int(required_bytes)
        if required < 0:
            return False, -1
        target = Path(path)
        while not target.exists() and target != target.parent:
            target = target.parent
        free = shutil.disk_usage(target).free
        return free >= required, free
    except Exception:
        return False, -1


def detect_duplicates(output_path: Path) -> bool:
    """Prüft ob die Ausgabedatei bereits existiert."""
    return output_path.exists()


def find_exe(candidates: list, fallback: str) -> str:
    """Findet eine ausführbare Datei in Kandidatenpfaden oder via PATH."""
    for p in candidates:
        if p and Path(p).exists():
            return str(p)
    found = shutil.which(fallback)
    if found:
        return found
    return candidates[0] if candidates else fallback


def detect_makemkv() -> str:
    return find_exe([
        r"C:\Program Files (x86)\MakeMKV\makemkvcon64.exe",
        r"C:\Program Files\MakeMKV\makemkvcon64.exe",
        r"C:\Program Files (x86)\MakeMKV\makemkvcon.exe",
        r"C:\Program Files\MakeMKV\makemkvcon.exe",
    ], "makemkvcon")


def tools_dir() -> Path:
    """Mitgelieferter 'tools'-Ordner neben der .exe (PyInstaller) bzw. im App-Ordner.
    Damit reisen ffmpeg/mkvmerge portabel mit dem Programm-Ordner mit."""
    import sys
    try:
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).resolve().parent
        else:
            base = Path(__file__).resolve().parent.parent
        return base / "tools"
    except Exception:
        return Path("tools")


def detect_mkvmerge() -> str:
    return find_exe([
        str(tools_dir() / "mkvmerge.exe"),
        r"C:\Program Files\MKVToolNix\mkvmerge.exe",
        r"C:\Program Files (x86)\MKVToolNix\mkvmerge.exe",
    ], "mkvmerge")


def detect_mkvpropedit(mkvmerge_path: str) -> str:
    parent = str(Path(mkvmerge_path).parent) if mkvmerge_path else ""
    return find_exe([
        str(tools_dir() / "mkvpropedit.exe"),
        str(Path(parent) / "mkvpropedit.exe") if parent else "",
        r"C:\Program Files\MKVToolNix\mkvpropedit.exe",
        r"C:\Program Files (x86)\MKVToolNix\mkvpropedit.exe",
    ], "mkvpropedit")


def is_german(lang: str) -> bool:
    return lang.lower() in GERMAN_CODES


def is_english(lang: str) -> bool:
    return lang.lower() in ENGLISH_CODES


def detect_hdr(codec_info: str) -> str:
    """Erkennt HDR/Dolby Vision aus Codec-Infos."""
    u = codec_info.upper()
    if "DOLBY VISION" in u or "DOVI" in u:
        return "DV"
    if "HDR10+" in u:
        return "HDR10+"
    if "HDR10" in u or "HDR" in u:
        return "HDR"
    return ""


def detect_resolution(res_str: str) -> str:
    """Erkennt Auflösung (4K/1080p/720p/SD) aus Auflösungs-String."""
    if not res_str:
        return ""
    m = re.match(r"(\d+)x(\d+)", res_str)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
        if w >= 3840 or h >= 2160:
            return "4K"
        if h >= 1080:
            return "1080p"
        if h >= 720:
            return "720p"
        return "SD"
    return ""
