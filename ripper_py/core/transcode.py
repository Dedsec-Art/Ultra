# core/transcode.py
"""
Optionales Nachbearbeiten der fertigen MKV (alles abschaltbar, Standard AUS):

* **Komprimieren** mit HandBrakeCLI (#4): Video neu kodieren (x265/AV1/NVENC, CRF),
  Audio & Untertitel verlustfrei durchreichen -> deutlich kleinere Datei.
  HDR10 wird über 10-Bit-Encoder mit durchgereicht.
* **Lautstärke angleichen** (#5): ffmpeg ``loudnorm`` (EBU R128) -> alle Filme
  gleich laut. Re-kodiert NUR die Tonspur, Video/Untertitel bleiben 1:1.

Die *Befehlsbauer* sind rein und damit testbar; die Runner rufen das jeweilige
Programm als Subprozess auf und melden Fortschritt. Wirft nie nach aussen.
"""

import math
import os
import queue
import re
import signal
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

_CNW = 0x08000000 if os.name == "nt" else 0

# HandBrakeCLI gibt Fortschritt als "… 12.34 %" aus; ffmpeg über "time=…".
_PCT_RE = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*%")


# ── Programme finden ──────────────────────────────────────────────────────────

def find_handbrake(cfg_path: str = "") -> str:
    """Sucht HandBrakeCLI. Liefert Pfad oder ''. Wirft nie."""
    cands = []
    if cfg_path:
        cands.append(cfg_path)
    w = shutil.which("HandBrakeCLI")
    if w:
        cands.append(w)
    cands += [
        r"C:\Program Files\HandBrake\HandBrakeCLI.exe",
        r"C:\Program Files (x86)\HandBrake\HandBrakeCLI.exe",
    ]
    for c in cands:
        try:
            if c and os.path.exists(c):
                return c
        except Exception:
            continue
    return ""


# ── Hardware-Encoder erkennen ─────────────────────────────────────────────────

_ALL_ENCODERS = (
    "x265_10bit", "x265", "x264_10bit", "x264",
    "nvenc_h265_10bit", "nvenc_h265", "nvenc_av1_10bit", "nvenc_av1", "nvenc_h264",
    "qsv_h265_10bit", "qsv_h265", "qsv_av1", "qsv_h264",
    "vce_h265_10bit", "vce_h265", "vce_h264",
    "svt_av1_10bit", "svt_av1",
)


def parse_encoders(help_text: str) -> set:
    """Liest aus der HandBrake-Hilfe die verfuegbaren Video-Encoder heraus. Pure."""
    t = help_text or ""
    return {e for e in _ALL_ENCODERS if e in t}


def available_encoders(handbrake: str = "", timeout: int = 20) -> set:
    """Fragt ``HandBrakeCLI --help`` ab und liefert die verfuegbaren Encoder als
    Menge. Leere Menge, wenn HandBrake fehlt. Wirft nie."""
    hb = handbrake or find_handbrake()
    if not hb or not Path(str(hb)).exists():
        return set()
    try:
        r = subprocess.run([str(hb), "--help"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=_CNW)
        return parse_encoders((r.stdout or "") + (r.stderr or ""))
    except Exception:
        return set()


def has_nvidia_gpu() -> bool:
    """Grobe Zusatzpruefung: ist ``nvidia-smi`` vorhanden? Wirft nie."""
    try:
        return bool(shutil.which("nvidia-smi"))
    except Exception:
        return False


def detect_hw_capabilities(handbrake: str = "") -> dict:
    """Fasst die Hardware-Encoder-Faehigkeiten zusammen. Wirft nie."""
    enc = available_encoders(handbrake)
    return {
        "encoders": sorted(enc),
        "nvenc_hevc": "nvenc_h265" in enc,
        "nvenc_av1": "nvenc_av1" in enc,
        "nvenc_h264": "nvenc_h264" in enc,
        "qsv_hevc": "qsv_h265" in enc,
        "qsv_av1": "qsv_av1" in enc,
        "vce_hevc": "vce_h265" in enc,
        "nvidia_smi": has_nvidia_gpu(),
    }


def choose_best_codec(handbrake: str = "", prefer: str = "hevc") -> str:
    """Waehlt den schnellsten *verfuegbaren* Codec als config-tauglichen String.
    Reihenfolge: NVENC -> QSV -> VCE -> Software. Wirft nie."""
    caps = detect_hw_capabilities(handbrake)
    if prefer == "av1" and caps.get("nvenc_av1"):
        return "av1_nvenc"
    if caps.get("nvenc_hevc"):
        return "hevc_nvenc"
    if caps.get("qsv_hevc"):
        return "hevc_qsv"
    if caps.get("vce_hevc"):
        return "hevc_vce"
    return "x265"


# ── Encoder-Wahl / Befehlsbau (pure) ──────────────────────────────────────────

def pick_encoder(codec: str = "x265", hdr: bool = False) -> str:
    """Bildet den HandBrake-Encodernamen. Bei HDR 10-Bit, damit HDR10 erhalten
    bleibt. Kennt Software- (x264/x265/SVT-AV1) UND Hardware-Encoder
    (NVIDIA NVENC, Intel QSV, AMD VCE). Pure.

    Empfohlen für deine NVIDIA-Karte: ``hevc_nvenc`` (schnell, HDR-tauglich).
    AV1-NVENC (``av1_nvenc``) nur auf RTX 40xx und neuer."""
    c = (codec or "x265").lower().replace("-", "_")
    # NVIDIA NVENC (GPU)
    if c in ("hevc_nvenc", "nvenc_hevc", "h265_nvenc", "nvenc_h265", "nvenc"):
        return "nvenc_h265_10bit" if hdr else "nvenc_h265"
    if c in ("av1_nvenc", "nvenc_av1"):
        return "nvenc_av1_10bit" if hdr else "nvenc_av1"
    if c in ("h264_nvenc", "nvenc_h264", "avc_nvenc"):
        return "nvenc_h264"
    # Intel Quick Sync (QSV)
    if c in ("hevc_qsv", "qsv_hevc", "h265_qsv"):
        return "qsv_h265_10bit" if hdr else "qsv_h265"
    if c in ("av1_qsv", "qsv_av1"):
        return "qsv_av1"
    # AMD VCE
    if c in ("hevc_vce", "vce_hevc", "h265_vce"):
        return "vce_h265_10bit" if hdr else "vce_h265"
    # Software
    if c in ("av1", "svt_av1", "svtav1"):
        return "svt_av1_10bit" if hdr else "svt_av1"
    if c in ("x264", "h264", "avc"):
        return "x264"
    return "x265_10bit" if hdr else "x265"


_NVENC_PRESETS = ("fastest", "faster", "fast", "medium", "slow", "slower", "slowest")
_SW_TO_NVENC = {
    "ultrafast": "fastest", "superfast": "fastest", "veryfast": "faster",
    "faster": "faster", "fast": "fast", "medium": "medium", "slow": "slow",
    "slower": "slower", "veryslow": "slowest", "placebo": "slowest",
}


def is_hardware_encoder(encoder: str) -> bool:
    """True, wenn der Encodername ein Hardware-Encoder ist (NVENC/QSV/VCE). Pure."""
    e = (encoder or "").lower()
    return any(tag in e for tag in ("nvenc", "qsv", "vce", "videotoolbox"))


def map_encoder_preset(preset: str, encoder: str) -> str:
    """Uebersetzt ein (Software-)Preset in ein fuer den Encoder gueltiges. Fuer
    NVENC wird auf das NVENC-Vokabular gemappt; sonst unveraendert. Pure."""
    p = (preset or "medium").lower()
    if is_hardware_encoder(encoder) and "nvenc" in encoder.lower():
        return p if p in _NVENC_PRESETS else _SW_TO_NVENC.get(p, "medium")
    return preset or "medium"


def build_handbrake_cmd(handbrake, src, dst, *, codec="x265", quality=22,
                        preset="medium", hdr=False, keep_audio=True,
                        keep_subs=True) -> list:
    """Baut den HandBrakeCLI-Befehl. Audio/Untertitel werden verlustfrei
    durchgereicht (``--aencoder copy``), nur Video wird neu kodiert. Pure.

    Bei Hardware-Encodern (NVENC) wird das Preset automatisch auf das passende
    Vokabular uebersetzt (siehe ``map_encoder_preset``)."""
    enc = pick_encoder(codec, hdr)
    eff_preset = map_encoder_preset(preset, enc)
    cmd = [str(handbrake), "-i", str(src), "-o", str(dst),
           "-e", enc, "-q", str(quality), "--encoder-preset", str(eff_preset)]
    if keep_audio:
        cmd += ["--all-audio", "--aencoder", "copy"]
    if keep_subs:
        cmd += ["--all-subtitles"]
    cmd += ["--keep-display-aspect", "--markers"]
    return cmd


def build_loudnorm_cmd(ffmpeg, src, dst, *, integrated=-16.0, true_peak=-1.5,
                       lra=11.0, acodec="ac3", abitrate="640k") -> list:
    """Baut den ffmpeg-Befehl fuer EBU-R128-Lautheitsangleich. Video & Untertitel
    werden 1:1 kopiert, nur Audio wird mit ``loudnorm`` neu kodiert. Pure."""
    af = f"loudnorm=I={integrated}:TP={true_peak}:LRA={lra}"
    # -threads 0: alle Prozessorkerne nutzen. Video/Untertitel werden nur
    # KOPIERT (1:1), nur die Audiospur wird neu kodiert – Threads betreffen
    # ausschliesslich diesen Audio-Schritt, nie die Video-Streams.
    return [str(ffmpeg), "-threads", "0", "-n", "-i", str(src), "-map", "0",
            "-c:v", "copy", "-c:s", "copy",
            "-c:a", str(acodec), "-b:a", str(abitrate),
            "-af", af, str(dst)]


def parse_percent(line: str):
    """Liest einen Prozentwert (0-100) aus einer Ausgabezeile. None, wenn keiner.
    Pure."""
    m = _PCT_RE.search(line or "")
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", "."))
    except ValueError:
        return None
    return v if 0.0 <= v <= 100.0 else None


# ── Sichere Staging-/Commit-Helfer ──────────────────────────────────────────────

def file_identity(path):
    """Stabile Identitaet einer regulaeren Datei, sonst ``None``. Wirft nie.

    Volume/File-ID schuetzen vor einem Austausch des Pfads; Groesse und mtime
    erkennen zusaetzlich In-Place-Aenderungen waehrend eines langen Encodes.
    Symlinks werden bewusst nicht als destruktiv ersetzbare Quelle akzeptiert.
    """
    try:
        st = os.stat(str(Path(path)), follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode):
            return None
        return (int(getattr(st, "st_dev", 0)),
                int(getattr(st, "st_ino", 0)),
                int(getattr(st, "st_size", -1)),
                int(getattr(st, "st_mtime_ns", 0)))
    except Exception:
        return None


def reserve_staging_output(source, label="postprod") -> tuple:
    """Reserviert eine eindeutige gleichlokale Arbeitsmappe samt Ausgabe.

    ``mkdtemp`` ist exklusiv; feste ``.tc.mkv``/``.norm.mkv``-Dateien anderer
    Laeufe werden weder als Encoderziel verwendet noch angefasst. Liefert
    ``(work_dir, output_path, error)`` und wirft nie.
    """
    try:
        src = Path(source)
        parent = src.parent
        if file_identity(src) is None or not parent.is_dir():
            return None, None, "Quelle ist keine regulaere Datei"
        safe_label = re.sub(r"[^a-z0-9_-]+", "-", str(label).lower()).strip("-")
        safe_label = (safe_label or "postprod")[:24]
        work_dir = Path(tempfile.mkdtemp(
            prefix=f".ultra-{safe_label}-", dir=str(parent)))
        output = work_dir / "output.mkv"
        if os.path.lexists(str(output)):
            return work_dir, None, "Reservierte Ausgabe ist unerwartet belegt"
        return work_dir, output, ""
    except Exception as exc:
        return None, None, f"Staging nicht moeglich: {type(exc).__name__}: {exc}"


def _move_no_replace(source, destination) -> None:
    """Verschiebt eine regulaere Datei atomar und ohne Ziel-Clobber."""
    src, dst = Path(source), Path(destination)
    identity = file_identity(src)
    if identity is None or file_identity(dst) is not None or os.path.lexists(str(dst)):
        if os.path.lexists(str(dst)):
            raise FileExistsError(str(dst))
        raise OSError("Quelle ist keine regulaere Datei")
    if os.name == "nt":
        # Unter Windows ist rename ein atomarer No-Clobber-Move. Anders als
        # Hardlink+Unlink besitzt er kein Fenster, in dem ein fremder
        # Zielaustausch danach die letzte Staging-Kopie loeschen liesse; zudem
        # funktioniert er auf exFAT und Shares ohne Hardlink-Unterstuetzung.
        os.rename(str(src), str(dst))
        if file_identity(dst) != identity or os.path.lexists(str(src)):
            raise OSError("No-Clobber-Verschiebung nicht verifizierbar")
        return

    anchor = src.with_name(
        f".{src.name}.move-anchor-{uuid.uuid4().hex}")
    try:
        # POSIX-Fallback: privater Anker behaelt eine Recovery-Kopie, bis das
        # Link+Unlink-Ergebnis identitaetsgeprueft ist.
        os.link(str(src), str(anchor))
        os.link(str(src), str(dst))
    except FileExistsError:
        try:
            anchor.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    except OSError:
        try:
            anchor.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    try:
        src.unlink()
    except Exception:
        try:
            if file_identity(dst) == identity and file_identity(src) == identity:
                dst.unlink()
        except Exception:
            pass
        try:
            anchor.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    if file_identity(dst) != identity or os.path.lexists(str(src)):
        try:
            if not os.path.lexists(str(src)) and file_identity(anchor) == identity:
                os.link(str(anchor), str(src))
        except Exception:
            pass
        raise OSError("No-Clobber-Verschiebung nicht verifizierbar")
    try:
        anchor.unlink()
    except Exception:
        # Der private Anker ist eine redundante, aber sichere Kopie. Nicht mit
        # einer riskanten Rollback-Loeschung reagieren.
        pass


def publish_output_no_clobber(staged, preferred, attempts=24) -> tuple:
    """Publiziert eine Ausgabe sichtbar, ohne vorhandene Datei zu ersetzen.

    Zuerst wird der vertraute Name (z. B. ``Film.tc.mkv``) versucht. Bei einer
    Kollision folgt ein unvorhersagbarer Name. Liefert ``(ok, path, error)``;
    im Fehlerfall bleibt das Staging unangetastet. Wirft nie.
    """
    try:
        src, wanted = Path(staged), Path(preferred)
        identity = file_identity(src)
        if identity is None:
            return False, None, "Staging-Ausgabe fehlt oder ist keine Datei"
        stage_root = os.path.normcase(str(src.parent.parent.resolve(strict=True)))
        wanted_root = os.path.normcase(str(wanted.parent.resolve(strict=True)))
        if stage_root != wanted_root:
            return False, None, "Ausgabe liegt nicht neben dem reservierten Staging"
        count = max(1, min(100, int(attempts)))
        for index in range(count):
            dst = wanted if index == 0 else wanted.with_name(
                f"{wanted.stem}-{uuid.uuid4().hex[:12]}{wanted.suffix}")
            try:
                _move_no_replace(src, dst)
            except FileExistsError:
                continue
            except Exception as exc:
                return (False, None,
                        f"Ausgabe nicht publizierbar: {type(exc).__name__}: {exc}")
            if file_identity(dst) == identity:
                return True, dst, ""
            return False, None, "Publizierte Ausgabe nicht verifizierbar"
        return False, None, "Kein freier eindeutiger Ausgabename gefunden"
    except Exception as exc:
        return False, None, f"Ausgabe nicht publizierbar: {type(exc).__name__}: {exc}"


def _preserve_after_failed_replace(staged, source, backup, reason,
                                   separate_path) -> tuple:
    """Bewahrt validierte Ausgabe und ggf. verschobene Quelle no-clobber."""
    notes = [str(reason)] if reason else []
    src = Path(source)
    bak = Path(backup) if backup is not None else None
    try:
        if bak is not None and file_identity(bak) is not None:
            if not os.path.lexists(str(src)):
                try:
                    _move_no_replace(bak, src)
                except Exception:
                    pass
            if file_identity(bak) is not None:
                original_name = src.with_name(src.stem + ".source-preserved.mkv")
                kept, kept_path, keep_error = publish_output_no_clobber(
                    bak, original_name)
                if kept and kept_path is not None:
                    notes.append(f"vorherige Quelle bewahrt: {kept_path.name}")
                elif keep_error:
                    notes.append(keep_error)
        ok, path, error = publish_output_no_clobber(staged, separate_path)
        if ok and path is not None:
            notes.append(f"validierte Ausgabe separat: {path.name}")
            return False, path, "; ".join(notes)
        if error:
            notes.append(error)
        # Die validierte Datei bleibt auch bei einem Publikationsfehler im
        # exklusiv reservierten Arbeitsordner erhalten.
        fallback = Path(staged) if file_identity(staged) is not None else None
        return False, fallback, "; ".join(notes)
    except Exception as exc:
        fallback = Path(staged) if file_identity(staged) is not None else None
        notes.append(f"Sicherung fehlgeschlagen: {type(exc).__name__}: {exc}")
        return False, fallback, "; ".join(notes)


def commit_validated_output(staged, source, expected_identity, *, replace,
                            separate_path) -> tuple:
    """Uebernimmt eine validierte Ausgabe mit Identitaets- und TOCTOU-Wache.

    Bei ``replace=True`` wird die Quelle zuerst no-clobber in den exklusiven
    Arbeitsordner verschoben und *danach* erneut identifiziert. Taucht im
    kritischen Fenster eine fremde Datei am Quellpfad auf, wird sie nie
    ueberschrieben; Original und validierte Ausgabe werden separat bewahrt.
    Liefert ``(requested_commit_ok, final_output_path, info)`` und wirft nie.
    """
    try:
        stage, src = Path(staged), Path(source)
        if file_identity(stage) is None:
            return False, None, "Validierte Staging-Ausgabe fehlt"
        if expected_identity is None:
            return _preserve_after_failed_replace(
                stage, src, None, "Quellidentitaet ist nicht belastbar",
                separate_path)
        if not replace:
            ok, path, error = publish_output_no_clobber(stage, separate_path)
            changed = file_identity(src) != expected_identity
            info = ("Quelle wurde waehrend der Verarbeitung veraendert"
                    if changed else "")
            if error:
                info = "; ".join(part for part in (info, error) if part)
            return ok, path, info

        if file_identity(src) != expected_identity:
            return _preserve_after_failed_replace(
                stage, src, None,
                "Original nicht ersetzt: Quelle wurde waehrend der Verarbeitung veraendert",
                separate_path)

        backup = stage.parent / "source-before-commit.mkv"
        if os.path.lexists(str(backup)):
            return _preserve_after_failed_replace(
                stage, src, None, "Interner Backup-Pfad ist belegt",
                separate_path)
        try:
            _move_no_replace(src, backup)
        except Exception as exc:
            return _preserve_after_failed_replace(
                stage, src, backup,
                f"Original nicht ersetzt: {type(exc).__name__}: {exc}",
                separate_path)

        # Diese Pruefung geschieht nach dem atomaren Wegnehmen des Quellpfads:
        # Auch ein Austausch exakt zwischen Vorpruefung und Move wird erkannt.
        if file_identity(backup) != expected_identity:
            return _preserve_after_failed_replace(
                stage, src, backup,
                "Original nicht ersetzt: Quellpfad wurde beim Commit ausgetauscht",
                separate_path)

        stage_identity = file_identity(stage)
        if stage_identity is None:
            return _preserve_after_failed_replace(
                stage, src, backup, "Validierte Staging-Ausgabe fehlt",
                separate_path)

        # Das Original wird vor dem Publish no-clobber aus dem Arbeitsordner
        # unter einen sichtbaren eindeutigen Sicherheitsnamen verschoben. Es
        # automatisch zu loeschen waere bei einem spaeten Quellpfad-Race nicht
        # atomar mit dem anschliessenden Publish der neuen Datei.
        preserved_preferred = src.with_name(
            f"{src.stem}.source-preserved-{uuid.uuid4().hex[:12]}"
            f"{src.suffix or '.mkv'}")
        preserved, preserved_path, preserve_error = publish_output_no_clobber(
            backup, preserved_preferred)
        if not preserved or preserved_path is None:
            return _preserve_after_failed_replace(
                stage, src, backup,
                "Vorherige Quelle konnte nicht sicher separat bewahrt werden: "
                f"{preserve_error or 'unbekannter Fehler'}",
                separate_path)
        preserve_note = ("Vorherige Quelle blieb als Sicherheitskopie erhalten: "
                         f"{preserved_path.name}")

        try:
            _move_no_replace(stage, src)
        except Exception as exc:
            ok, path, info = _preserve_after_failed_replace(
                stage, src, backup,
                f"Original nicht ersetzt: {type(exc).__name__}: {exc}",
                separate_path)
            return ok, path, "; ".join(
                part for part in (preserve_note, info) if part)
        if file_identity(src) != stage_identity:
            ok, path, info = _preserve_after_failed_replace(
                stage, src, backup,
                "Ersetzte Ausgabe ist nicht identisch mit dem Staging",
                separate_path)
            return ok, path, "; ".join(
                part for part in (preserve_note, info) if part)
        return True, src, preserve_note
    except Exception as exc:
        return False, None, f"Commit nicht moeglich: {type(exc).__name__}: {exc}"


def release_staging_directory(work_dir) -> bool:
    """Entfernt ausschliesslich eine leere eigene Staging-Mappe. Wirft nie."""
    try:
        path = Path(work_dir)
        path.rmdir()
        return not path.exists()
    except Exception:
        return False


# ── Runner (Subprozess) ───────────────────────────────────────────────────────

def _stop_process_tree(proc) -> None:
    """Beendet den Encoder samt Kindprozessen und reap't ihn. Wirft nie."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            proc.communicate(timeout=1)
            return
    except Exception:
        pass
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=10, creationflags=_CNW)
        except Exception:
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass
    try:
        proc.communicate(timeout=5)
    except Exception:
        pass


def run_command(cmd, on_progress=None, on_log=None, timeout=None,
                cancel=lambda: False) -> tuple:
    """Fuehrt einen Encoder reaktionsfaehig und mit Prozessgrenze aus.

    stdout wird in einem Reader-Thread gesammelt. Dadurch werden Abbruch und
    Zeitlimit auch dann mindestens zehnmal pro Sekunde geprueft, wenn das
    externe Programm minutenlang keine Zeile ausgibt. Jeder Fehlerpfad beendet
    und reap't den gesamten Prozessbaum. Liefert ``(ok, err)``; wirft nie.
    """
    proc = None
    try:
        popen_kwargs = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "creationflags": _CNW,
            "bufsize": 1,
        }
        if os.name != "nt":
            popen_kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **popen_kwargs)
    except FileNotFoundError:
        return False, "Programm nicht gefunden"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"

    lines = queue.Queue()
    finished = object()

    def _read_output():
        try:
            stream = proc.stdout
            if stream is not None:
                for raw in stream:
                    lines.put(raw)
        except Exception as exc:
            lines.put(("reader-error", type(exc).__name__))
        finally:
            lines.put(finished)

    try:
        reader = threading.Thread(target=_read_output, daemon=True,
                                  name="ultra-encoder-output")
        reader.start()
        deadline = None
        if timeout is not None:
            seconds = float(timeout)
            if not math.isfinite(seconds) or seconds < 0:
                raise ValueError("ungueltiges Zeitlimit")
            deadline = time.monotonic() + seconds

        last = -1
        reader_done = False
        while True:
            if bool(cancel()):
                _stop_process_tree(proc)
                return False, "Abgebrochen"
            if deadline is not None and time.monotonic() >= deadline:
                _stop_process_tree(proc)
                return False, "Zeitueberschreitung"
            if reader_done and proc.poll() is not None:
                break
            try:
                item = lines.get(timeout=0.1)
            except queue.Empty:
                continue
            if item is finished:
                reader_done = True
                continue
            if isinstance(item, tuple) and item[:1] == ("reader-error",):
                raise OSError(f"Ausgabe nicht lesbar: {item[1]}")
            line = str(item).rstrip()
            if on_log and line:
                on_log(line)
            pct = parse_percent(line)
            if pct is not None and on_progress and int(pct) != last:
                last = int(pct)
                on_progress(pct)

        # Der Prozess ist bereits beendet; der explizite wait reap't ihn ohne
        # einen neuen unkontrollierten Blockierpfad zu oeffnen.
        proc.wait(timeout=0)
    except Exception as e:
        _stop_process_tree(proc)
        return False, f"{type(e).__name__}: {e}"
    return ((proc.returncode == 0),
            ("" if proc.returncode == 0 else f"Exit {proc.returncode}"))


def transcode_file(handbrake, src, dst, *, codec="x265", quality=22,
                   preset="medium", hdr=False, on_progress=None, on_log=None,
                   cancel=lambda: False) -> tuple:
    """Komprimiert ``src`` nach ``dst`` mit HandBrakeCLI. Liefert (ok, err)."""
    if not handbrake or not Path(str(handbrake)).exists():
        return False, "HandBrakeCLI nicht gefunden"
    if file_identity(src) is None:
        return False, "Quelldatei fehlt"
    if os.path.lexists(str(Path(dst))):
        return False, "Zieldatei existiert bereits"
    cmd = build_handbrake_cmd(handbrake, src, dst, codec=codec, quality=quality,
                              preset=preset, hdr=hdr)
    return run_command(cmd, on_progress=on_progress, on_log=on_log, cancel=cancel)


def normalize_file(ffmpeg, src, dst, *, on_progress=None, on_log=None,
                   cancel=lambda: False) -> tuple:
    """Gleicht die Lautheit von ``src`` an (EBU R128) und schreibt ``dst``.
    Liefert (ok, err)."""
    if not ffmpeg or not Path(str(ffmpeg)).exists():
        return False, "ffmpeg nicht gefunden"
    if file_identity(src) is None:
        return False, "Quelldatei fehlt"
    if os.path.lexists(str(Path(dst))):
        return False, "Zieldatei existiert bereits"
    cmd = build_loudnorm_cmd(ffmpeg, src, dst)
    return run_command(cmd, on_progress=on_progress, on_log=on_log, cancel=cancel)
