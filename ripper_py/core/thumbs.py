# core/thumbs.py  –  Vorschaubilder via ffmpeg (isoliert, wirft nie)
# Nutzt ffmpegs bluray-Protokoll mit der EXAKTEN MPLS-Playlist-Nummer
# (z.B. -playlist 6 für 00006.mpls) -> kein Zuordnungs-Problem. Die
# Entschlüsselung läuft über libaacs/libmmbd (MakeMKV-Integration „System").
import subprocess
from pathlib import Path
from shutil import which

_NO_WINDOW = 0x08000000


def detect_ffmpeg() -> str:
    """Findet ffmpeg.exe automatisch: PATH, übliche Installationsorte UND
    entpackte ffmpeg-Builds in Desktop/Downloads (z.B. ffmpeg-...-full_build\\bin).
    Gibt den Pfad zurück oder ''. Wirft nie."""
    # Mitgelieferter 'tools'-Ordner neben der .exe (portabel) zuerst
    try:
        import sys
        if getattr(sys, "frozen", False):
            tb = Path(sys.executable).resolve().parent / "tools" / "ffmpeg.exe"
        else:
            tb = Path(__file__).resolve().parent.parent / "tools" / "ffmpeg.exe"
        if tb.exists():
            return str(tb)
    except Exception:
        pass
    p = which("ffmpeg")
    if p:
        return p
    for c in (r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
              r"C:\ffmpeg\bin\ffmpeg.exe",
              r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
              r"C:\Program Files\MKVToolNix\ffmpeg.exe"):
        try:
            if Path(c).exists():
                return c
        except Exception:
            continue
    # Entwicklungs-/Portable-Layout: entpackter Vollbuild direkt neben dem
    # Projektordner (z. B. ``Ultra/ffmpeg-...-full_build/bin``). Die bisherige
    # Desktop-Suche erreicht diese zusaetzliche Verzeichnisebene nicht.
    try:
        import sys
        if not getattr(sys, "frozen", False):
            project_root = Path(__file__).resolve().parents[2]
            hits = sorted(project_root.glob("ffmpeg*-full_build/bin/ffmpeg.exe"))
            for hit in hits:
                if hit.is_file():
                    return str(hit)
    except Exception:
        pass
    # Entpackte Builds in typischen Benutzerordnern suchen
    try:
        home = Path.home()
        roots = [home / "Desktop", home / "Downloads", home,
                 home / "OneDrive" / "Desktop", home / "OneDrive" / "Downloads"]
        patterns = ("ffmpeg.exe", "bin/ffmpeg.exe",
                    "*/ffmpeg.exe", "*/bin/ffmpeg.exe",
                    "ffmpeg*/ffmpeg.exe", "ffmpeg*/bin/ffmpeg.exe")
        for root in roots:
            try:
                if not root.exists():
                    continue
                for pat in patterns:
                    for hit in root.glob(pat):
                        if hit.is_file():
                            return str(hit)
            except Exception:
                continue
    except Exception:
        pass
    return ""


def detect_ffprobe(ffmpeg: str = "") -> str:
    """Findet ffprobe.exe – bevorzugt direkt neben einem bekannten ffmpeg.
    Gibt den Pfad zurück oder ''. Wirft nie."""
    try:
        if ffmpeg:
            cand = Path(ffmpeg).with_name("ffprobe.exe")
            if cand.exists():
                return str(cand)
    except Exception:
        pass
    p = which("ffprobe")
    if p:
        return p
    f = detect_ffmpeg()
    if f:
        try:
            cand = Path(f).with_name("ffprobe.exe")
            if cand.exists():
                return str(cand)
        except Exception:
            pass
    return ""


def probe_duration(ffprobe: str, media_path, timeout: int = 30) -> float:
    """Laufzeit einer Datei in Sekunden via ffprobe (0.0 bei Fehler). Wirft nie."""
    try:
        if not ffprobe or not Path(str(media_path)).exists():
            return 0.0
        cmd = [ffprobe, "-v", "error", "-show_entries", "format=duration",
               "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)]
        out = subprocess.run(cmd, creationflags=_NO_WINDOW, timeout=timeout,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        txt = (out.stdout or b"").decode("utf-8", "replace").strip()
        return float(txt) if txt else 0.0
    except Exception:
        return 0.0


def probe_stream_counts(ffprobe: str, media_path, timeout: int = 30) -> tuple:
    """Zählt Audio- und Untertitelspuren einer Datei via ffprobe.
    Gibt (n_audio, n_subtitle) zurück; (-1, -1) bei Fehler. Wirft nie."""
    try:
        if not ffprobe or not Path(str(media_path)).exists():
            return (-1, -1)
        cmd = [ffprobe, "-v", "error", "-show_entries", "stream=codec_type",
               "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)]
        out = subprocess.run(cmd, creationflags=_NO_WINDOW, timeout=timeout,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        txt = (out.stdout or b"").decode("utf-8", "replace")
        n_audio = txt.count("audio")
        n_sub   = txt.count("subtitle")
        return (n_audio, n_sub)
    except Exception:
        return (-1, -1)


def grab_bluray_thumb(ffmpeg: str, drive_letter: str, playlist_nr: int,
                      out_png, at_sec: int = 120, width: int = 480,
                      timeout: int = 90) -> bool:
    """Standbild aus einer Blu-ray-PLAYLIST (entschlüsselt via libaacs/libmmbd).
    drive_letter z.B. 'F'; playlist_nr = MPLS-Nummer. Wirft nie."""
    try:
        letter = (drive_letter or "").rstrip(":").strip()
        if not letter or not ffmpeg:
            return False
        mrl = f"bluray:{letter}:\\"
        cmd = [ffmpeg, "-y", "-playlist", str(int(playlist_nr)),
               "-i", mrl, "-ss", str(int(at_sec)),
               "-frames:v", "1", "-vf", f"scale={int(width)}:-1",
               "-q:v", "3", str(out_png)]
        subprocess.run(cmd, creationflags=_NO_WINDOW, timeout=timeout,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return Path(out_png).exists() and Path(out_png).stat().st_size > 0
    except Exception:
        return False


def grab_file_thumb(ffmpeg: str, media_path, out_png,
                    at_sec: int = 120, width: int = 480, timeout: int = 90) -> bool:
    """Standbild aus einer Datei (MKV/ISO). Wirft nie."""
    try:
        if not ffmpeg:
            return False
        cmd = [ffmpeg, "-y", "-ss", str(int(at_sec)), "-i", str(media_path),
               "-frames:v", "1", "-vf", f"scale={int(width)}:-1",
               "-q:v", "3", str(out_png)]
        subprocess.run(cmd, creationflags=_NO_WINDOW, timeout=timeout,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return Path(out_png).exists() and Path(out_png).stat().st_size > 0
    except Exception:
        return False
