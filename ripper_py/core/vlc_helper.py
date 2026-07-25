# core/vlc_helper.py  –  VLC als Absicherungsebene
# Drei Funktionen:
#   1) Ergebnis pruefen  -> fertige MKV in VLC abspielen
#   2) Quelle pruefen     -> Disc/ISO in VLC oeffnen (ist sie lesbar?)
#   3) Notfall-Rip        -> Quelle per VLC in eine MKV dumpen (Best-effort, v.a. DVD)
import os
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

_NO_WINDOW = 0x08000000


def detect_vlc() -> str:
    """Findet vlc.exe. Gibt den Pfad zurueck oder '' wenn nicht gefunden."""
    candidates = [
        r"C:\Program Files\VideoLAN\VLC\vlc.exe",
        r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    # Registry-Fallback
    try:
        import winreg
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\VideoLAN\VLC") as k:
                    val, _ = winreg.QueryValueEx(k, "InstallDir")
                    p = Path(val) / "vlc.exe"
                    if p.exists():
                        return str(p)
            except OSError:
                continue
    except Exception:
        pass
    return ""


def vlc_play(vlc: str, target: str, extra_args=None) -> tuple[bool, str]:
    """Oeffnet eine Datei / ISO / ein Laufwerk in VLC zum Abspielen (Vorschau /
    Quelle pruefen). target z.B. 'D:/Media/Film.mkv', 'F:/disc.iso' oder 'F:\\'.
    extra_args: zusaetzliche VLC-Optionen, z.B. ['--vout=direct3d9'] fuer
    BD-J-Menues (der DX11-Vout kann das YUVA-Menue-Overlay nicht blenden ->
    'blending YUVA to DX11 failed'-Spam und unsichtbares Menue)."""
    if not vlc or not Path(vlc).exists():
        return False, "VLC wurde nicht gefunden."
    try:
        cmd = [vlc] + [str(a) for a in (extra_args or [])]
        if target:
            cmd.append(target)                     # ohne target: VLC leer öffnen
        subprocess.Popen(cmd, creationflags=_NO_WINDOW)
        return True, ""
    except Exception as e:
        return False, str(e)


def makemkv_stream_start(makemkv: str, source: str, port: int = 51000):
    """Startet MakeMKVs Streaming-Server: MakeMKV ENTSCHLÜSSELT die Disc/ISO und
    stellt die Titel als UPnP/HTTP-Stream bereit, den VLC abspielen kann – auch bei
    kopiergeschützten Blu-rays (VLC allein kann das nicht).
    source: 'disc:N' oder 'iso:Pfad'. Gibt den laufenden Popen-Prozess zurück
    (mit makemkv_stream_stop beenden) oder None."""
    if not makemkv or not Path(makemkv).exists():
        return None
    cmd = [makemkv, "-r", "stream", "--upnp=1",
           "--bindip=127.0.0.1", f"--bindport={port}", source]
    try:
        return subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=_NO_WINDOW)
    except Exception:
        return None


def makemkv_stream_stop(proc) -> None:
    """Beendet den MakeMKV-Streaming-Server."""
    if proc:
        try:
            proc.kill()
        except Exception:
            pass


def _move_no_clobber(source, destination) -> bool:
    """Publiziert eine Datei atomar, ohne ein spaetes Ziel zu ersetzen."""
    try:
        src, dst = Path(source), Path(destination)
        if not src.is_file() or dst.exists():
            return False
        if os.name == "nt":
            os.rename(str(src), str(dst))
        else:
            os.link(str(src), str(dst))
            try:
                src.unlink()
            except Exception:
                try:
                    dst.unlink()
                except Exception:
                    pass
                raise
        return dst.is_file() and not src.exists()
    except Exception:
        return False


def _validate_vlc_output(path, mkvmerge, ffmpeg) -> tuple[bool, str]:
    try:
        try:
            from .postprocess import validate_media_output
        except ImportError:
            from postprocess import validate_media_output
        return validate_media_output(path, mkvmerge, ffmpeg)
    except Exception as exc:
        return False, f"Ausgabe nicht pruefbar: {type(exc).__name__}"


def _retain_vlc_partial(stage, requested_output) -> Path | None:
    """Macht eine Arbeitsdatei sichtbar, ohne etwas zu clobbern."""
    try:
        src, target = Path(stage), Path(requested_output)
        if not src.is_file():
            return None
        for _ in range(8):
            retained = target.with_name(
                f"{target.stem}.vlc-recovery-{uuid.uuid4().hex[:12]}.mkv")
            if _move_no_clobber(src, retained):
                return retained
        return None
    except Exception:
        return None


def vlc_rip_async(vlc: str, source: str, out_path,
                  on_done, on_log=None, *, mkvmerge="", ffmpeg="") -> None:
    """Notfall-Rip: kopiert/dumpt die Quelle ueber VLC in eine MKV (Stream-Copy,
    keine Neukodierung). Best-effort – funktioniert v.a. bei DVDs; Blu-rays mit
    Kopierschutz bekommt VLC meist nicht. Laeuft im Hintergrund-Thread.
    source: Pfad zur ISO/Datei ODER 'dvd:///F:' / 'bluray:///F:'.
    """
    try:
        requested = Path(out_path)
    except Exception:
        requested = Path()

    def _done(ok, error):
        try:
            on_done(bool(ok), str(error or ""))
        except Exception:
            pass

    def _log(message):
        try:
            if on_log:
                on_log(str(message))
        except Exception:
            pass

    def _run():
        stage_dir = None
        stage = None
        outcome = (False, "VLC-Auftrag wurde nicht abgeschlossen.")
        try:
            tool = Path(str(vlc))
            if not tool.is_file() or not str(source or "").strip():
                outcome = (False, "VLC oder Quelle wurde nicht gefunden.")
                return
            requested.parent.mkdir(parents=True, exist_ok=True)
            if requested.exists():
                outcome = (
                    False,
                    "Zieldatei existiert bereits und wurde nicht ueberschrieben.",
                )
                return
            stage_dir = Path(tempfile.mkdtemp(
                prefix=f".{requested.stem}.vlc-", dir=str(requested.parent)))
            stage = stage_dir / requested.name
            # VLC schreibt ausschliesslich in den exklusiven Staging-Ordner.
            cmd = [
                str(tool), "-I", "dummy", "--no-video-title-show",
                "--play-and-exit", str(source),
                "--sout", f'#standard{{access=file,mux=mkv,dst="{stage}"}}',
                "--sout-keep",
            ]
            _log(f"[VLC] Notfall-Rip: {source} -> {requested.name}")
            result = subprocess.run(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=_NO_WINDOW, timeout=24 * 3600)
            if result.returncode != 0:
                retained = _retain_vlc_partial(stage, requested)
                suffix = f" Arbeitsdatei: {retained}" if retained else ""
                outcome = (
                    False,
                    f"VLC fehlgeschlagen (Exit {result.returncode}).{suffix}",
                )
                return
            valid, validation_error = _validate_vlc_output(
                stage, mkvmerge, ffmpeg)
            if valid is not True:
                retained = _retain_vlc_partial(stage, requested)
                suffix = f" Arbeitsdatei: {retained}" if retained else ""
                outcome = (
                    False,
                    "VLC-Ausgabe ist nicht vollstaendig verifiziert: "
                    f"{validation_error}.{suffix}",
                )
                return
            if not _move_no_clobber(stage, requested):
                retained = _retain_vlc_partial(stage, requested)
                suffix = f" Gepruefte Ausgabe: {retained}" if retained else ""
                outcome = (
                    False,
                    "Ziel ist waehrend des Rips erschienen; es wurde "
                    f"nicht ueberschrieben.{suffix}",
                )
                return
            outcome = (True, "")
        except Exception as e:
            retained = _retain_vlc_partial(stage, requested) if stage else None
            suffix = f" Arbeitsdatei: {retained}" if retained else ""
            outcome = (False, f"{type(e).__name__}: {e}.{suffix}")
        finally:
            try:
                if stage_dir and stage_dir.exists():
                    # Nur den nachweislich leeren exklusiven Ordner entfernen.
                    # Unerwartete Inhalte bleiben als Recovery erhalten.
                    stage_dir.rmdir()
            except Exception:
                pass
            # Der Callback ist der beobachtbare Abschluss des Workers. Er darf
            # deshalb erst nach dem Cleanup feuern; sonst kann der Aufrufer den
            # noch vorhandenen Staging-Ordner als fertigen Zustand beobachten.
            _done(*outcome)

    try:
        threading.Thread(target=_run, daemon=True,
                         name="ultra-vlc-fallback").start()
    except Exception as exc:
        _done(False, f"VLC-Thread konnte nicht starten: {exc}")
